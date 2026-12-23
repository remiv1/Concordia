"""Routes Flask des modèles et de l'éditeur visuel."""
from datetime import date
import json
from secrets import token_urlsafe
from typing import Any
from urllib.parse import quote
from uuid import UUID

from flask import Blueprint, Response, current_app, request, session
from itsdangerous import BadData, URLSafeSerializer

from . import editor, http

blueprint = Blueprint("models", __name__)
_MODEL_ENDPOINT = "/model"
_OPERATIONS_ENDPOINT = "/model/operations"
_MODELS_VIEW = ".models"
_CHOOSE_MODEL = "Choisissez un modèle."


def group_versions(versions: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Regroupe les versions par modèle et les trie de la plus récente à la plus ancienne."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for version in versions:
        groups.setdefault(version["id"], []).append(version)
    for group in groups.values():
        group.sort(key=lambda item: tuple(int(part) for part in item["version"].split(".")),
                   reverse=True)
    return sorted(groups.values(), key=lambda group: (group[0]["name"].casefold(), group[0]["id"]))


def _serializer() -> URLSafeSerializer:
    secret = current_app.secret_key
    if secret is None:
        raise RuntimeError("Configurer CONCORDIA_UI_SECRET.")
    if "draft_scope" not in session:
        session["draft_scope"] = token_urlsafe(32)
    return URLSafeSerializer(secret, salt=f"model:{session['draft_scope']}")


def _read_only(doc: dict[str, Any], editing: bool, base_version: str | None) -> bool:
    return editing and base_version is None and (
        doc["model"]["archived"] or doc["model"]["status"] == "AUTONOMOUS"
    )


def _editor( # pylint: disable=R0913
    doc: dict[str, Any],
    operations: dict[str, Any],
    edit: bool,
    step: int = 0,
    previous: int | None = None,
    base_version: str | None = None,
    source_version: str | None = None,
    proposal_id: str | None = None,
    **context: Any,
) -> str:
    direction = ""
    if previous is not None and previous != step:
        direction = "forward" if step > previous else "back"
    return http.page(
        "editor.html", document=doc, editing=edit, step=step, steps=editor.STEPS,
        direction=direction, base_version=base_version, source_version=source_version,
        read_only=_read_only(doc, edit, base_version),
        counts=editor.step_counts(doc), field_types=editor.FIELD_TYPES,
        field_labels=editor.LABELS,
        tree=editor.tree(editor.schema_for(doc, operations, edit, step), doc),
        draft=_serializer().dumps({
            "document": doc, "editing": edit, "step": step, "base_version": base_version,
            "source_version": source_version, "proposal_id": proposal_id,
        }), **context,
    )


def _validate(doc: dict[str, Any], editing: bool) -> None:
    info = doc["model"]
    immutable = False
    if editing and info["status"] == "AUTONOMOUS":
        saved = http.api_json("GET", f"/model/{quote(info['id'], safe='')}")["document"]["model"]
        immutable = saved["status"] == "AUTONOMOUS" and saved["version"] == info["version"]
    if not immutable:
        info["metadata"]["updated_at"] = date.today().isoformat()
    http.api_json("POST", "/model/validate", json=doc)
    if not doc["decision_policy"]["rules"]:
        raise http.APIError(422, ["Ajoutez au moins une étape de décision."],
                            [["decision_policy"]])
    if doc.get("grouping") and not doc["grouping"]["decision_policy"]["rules"]:
        raise http.APIError(422, ["Ajoutez une étape de décision pour les rapprochements groupés."],
                            [["grouping"]])


def _target(action: str, step: int) -> int | None:
    if not action.startswith("step:"):
        return None
    try:
        target = int(action.removeprefix("step:"))
    except ValueError:
        return step
    return min(max(target, 0), len(editor.STEPS) - 1)


def _error_step(error: http.APIError, step: int) -> int:
    steps = [editor.step_for(location) for location in error.locations]
    return next((item for item in steps if item is not None), step)


@blueprint.get("/models")
def models() -> str:
    """Affiche la liste des modèles."""
    return http.page("models.html", models=group_versions(http.api_json("GET", _MODEL_ENDPOINT)))


@blueprint.get("/models/edit")
def edit_model() -> str:
    """Ouvre un modèle existant ou un nouveau brouillon."""
    model_id = request.args.get("id")
    doc = (http.api_json("GET", f"/model/{quote(model_id, safe='')}", params={
        "version": request.args.get("version")
    })["document"] if model_id else editor.new_model())
    return _editor(doc, http.api_json("GET", _OPERATIONS_ENDPOINT), bool(model_id))


@blueprint.get("/models/new-version")
def new_version() -> str:
    """Prépare une nouvelle version à partir d'une version enregistrée."""
    model_id = request.args.get("id")
    if not model_id:
        raise http.APIError(400, [_CHOOSE_MODEL])
    path = f"/model/{quote(model_id, safe='')}"
    latest = http.api_json("GET", path)["document"]
    base_version = latest["model"]["version"]
    source_version = request.args.get("version") or base_version
    doc = (http.api_json("GET", path, params={"version": source_version})["document"]
           if source_version != base_version else latest)
    info = doc["model"]
    major, minor, patch = (int(part) for part in base_version.split("."))
    info["version"] = f"{major}.{minor}.{patch + 1}"
    info["status"] = latest["model"]["status"]
    info["archived"] = False
    return _editor(doc, http.api_json("GET", _OPERATIONS_ENDPOINT), True,
                   base_version=base_version, source_version=source_version)


def _proposals_page(
    model_id: str, warning: str | None = None, details: list[str] | None = None,
) -> str:
    model = http.api_json("GET", f"/model/{quote(model_id, safe='')}")["document"]
    proposals = http.api_json("GET", "/ai/proposals", "ai", params={"model_id": model_id}) # pylint: disable=W0621
    return http.page(
        "ai_proposals.html", model=model, proposals=proposals, warning=warning, details=details,
    )


@blueprint.get("/models/proposals")
def proposals() -> str:
    """Affiche les propositions d'évolution d'un modèle."""
    model_id = request.args.get("id")
    if not model_id:
        raise http.APIError(400, [_CHOOSE_MODEL])
    return _proposals_page(model_id)


@blueprint.post("/models/proposals")
def generate_proposal() -> str | Response:
    """Demande une analyse des décisions humaines de la version courante."""
    model_id = request.form.get("model_id", "")
    if not model_id:
        raise http.APIError(400, [_CHOOSE_MODEL])
    result = http.api_json("POST", "/ai/proposals", "ai", params={"model_id": model_id})
    if result["warning"] is not None:
        warning = result["warning"]
        details = http.format_details(warning["details"]) if warning.get("details") else None
        return _proposals_page(model_id, warning=warning["message"], details=details)
    return http.redirect(".proposals", id=model_id)


@blueprint.get("/models/proposals/<uuid:proposal_id>/edit")
def edit_proposal(proposal_id: UUID) -> str:
    """Ouvre une proposition en vue de créer une nouvelle version."""
    proposal = http.api_json("GET", f"/ai/proposals/{proposal_id}", "ai")
    if proposal["status"] != "pending" or not proposal["base_current"]:
        raise http.APIError(409, ["La proposition ou son modèle de départ a changé."])
    return _editor(
        proposal["document"], http.api_json("GET", _OPERATIONS_ENDPOINT), True,
        base_version=proposal["base_version"], source_version=proposal["base_version"],
        proposal_id=str(proposal_id), notice=proposal["explanation"],
    )


@blueprint.post("/models/proposals/<uuid:proposal_id>/reject")
def reject_proposal(proposal_id: UUID) -> Response:
    """Rejette une proposition sans modifier le modèle."""
    proposal = http.api_json("POST", f"/ai/proposals/{proposal_id}/reject", "ai")
    return http.redirect(".proposals", id=proposal["model_id"])


def _archive_autonomous(doc: dict[str, Any]) -> None:
    info = doc["model"]
    if info["archived"] or info["status"] != "AUTONOMOUS":
        raise http.APIError(409, ["Cette version ne peut pas être archivée."])
    current = http.api_json("GET", f"/model/{quote(info['id'], safe='')}")["document"]
    if (current["model"]["version"] != info["version"] or current["model"]["archived"]
            or current["model"]["status"] != "AUTONOMOUS"):
        raise http.APIError(409, ["Cette version n'est plus disponible pour l'archivage."])
    current["model"]["archived"] = True
    http.api_json("PUT", _MODEL_ENDPOINT, json=current)


def _submit_read_only(
    doc: dict[str, Any], operations: dict[str, Any], step: int, action: str,
) -> str | Response:
    target = _target(action, step)
    if target is not None:
        return _editor(doc, operations, True, target, step)
    if action != "archive":
        raise http.APIError(409, ["Cette version est consultable en lecture seule."])
    try:
        _archive_autonomous(doc)
    except http.APIError as error:
        return _editor(doc, operations, True, step, errors=error.details)
    return http.redirect(_MODELS_VIEW)


def _submit_ai_creation(doc: dict[str, Any], operations: dict[str, Any], step: int) -> str:
    try:
        samples = json.loads(request.form.get("ai_samples", ""))
    except ValueError as error:
        raise http.APIError(400, ["Sélectionnez les deux fichiers pour l'IA."]) from error
    try:
        result = http.api_json(
            "POST", "/ai/creation", "ai", json={"document": doc, "samples": samples},
        )
    except http.APIError as error:
        return _editor(doc, operations, False, step, errors=error.details)
    if result["warning"] is not None:
        warning = result["warning"]
        errors = [warning["message"]]
        if warning.get("details"):
            errors.extend(http.format_details(warning["details"]))
        return _editor(doc, operations, False, step, errors=errors)
    return _editor(
        result["proposal"]["document"], operations, False,
        notice=result["proposal"]["explanation"],
    )


def _persist_document(
    doc: dict[str, Any], editing: bool, action: str,
    base_version: str | None, proposal_id: str | None,
) -> Response | None:
    _validate(doc, editing)
    if base_version is not None:
        params: dict[str, str | bool] = {"base_version": base_version}
        if proposal_id is not None:
            params["proposal_id"] = proposal_id
        if action == "validate":
            params["dry_run"] = True
        http.api_json("PUT", _MODEL_ENDPOINT, params=params, json=doc)
        if action == "save":
            return http.redirect(_MODELS_VIEW)
    if action == "save":
        http.api_json("PUT" if editing else "POST", _MODEL_ENDPOINT, json=doc)
        return http.redirect(_MODELS_VIEW)
    return None


@blueprint.post("/models/edit")
def submit_model() -> str | Response:
    """Met à jour l'étape courante, change d'étape, vérifie ou enregistre le brouillon."""
    operations = http.api_json("GET", _OPERATIONS_ENDPOINT)
    try:
        draft = _serializer().loads(request.form.get("draft", ""))
    except BadData as error:
        message = "Le brouillon n'est plus valide. Ouvrez à nouveau l'éditeur."
        raise http.APIError(400, [message]) from error
    previous, editing = draft["document"], draft["editing"]
    step = int(draft.get("step", 0))
    base_version = draft.get("base_version")
    source_version = draft.get("source_version")
    proposal_id = draft.get("proposal_id")
    action = request.form.get("editor_action", "")
    if _read_only(previous, editing, base_version):
        return _submit_read_only(previous, operations, step, action)
    doc = editor.read(
        editor.tree(editor.schema_for(previous, operations, editing, step), previous),
        request.form, action,
    )
    if editor.STEPS[step].key == "columns":
        editor.read_columns(doc, request.form)
    target = _target(action, step)
    if target is not None:
        return _editor(doc, operations, editing, target, step, base_version=base_version,
                       source_version=source_version, proposal_id=proposal_id)
    if action == "ai_create" and not editing:
        return _submit_ai_creation(doc, operations, step)
    if action not in ("validate", "save"):
        return _editor(doc, operations, editing, step, base_version=base_version,
                       source_version=source_version, proposal_id=proposal_id)
    try:
        response = _persist_document(doc, editing, action, base_version, proposal_id)
        if response is not None:
            return response
    except http.APIError as error:
        return _editor(
            doc,
            operations,
            editing,
            _error_step(error, step),
            step,
            base_version=base_version,
            source_version=source_version,
            proposal_id=proposal_id,
            errors=error.details,
        )
    return _editor(doc, operations, editing, step, base_version=base_version,
                   source_version=source_version, proposal_id=proposal_id,
                   notice="Le modèle est valide.")
