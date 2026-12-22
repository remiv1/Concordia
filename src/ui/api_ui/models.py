"""Routes Flask des modèles et de l'éditeur visuel."""
from datetime import date
from secrets import token_urlsafe
from typing import Any
from urllib.parse import quote

from flask import Blueprint, Response, current_app, request, session
from itsdangerous import BadData, URLSafeSerializer

from . import editor, http

blueprint = Blueprint("models", __name__)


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


def _editor(doc: dict[str, Any], operations: dict[str, Any], edit: bool, step: int = 0,
            previous: int | None = None, **context: Any) -> str:
    direction = ""
    if previous is not None and previous != step:
        direction = "forward" if step > previous else "back"
    return http.page(
        "editor.html", document=doc, editing=edit, step=step, steps=editor.STEPS,
        direction=direction,
        counts=editor.step_counts(doc), field_types=editor.FIELD_TYPES,
        field_labels=editor.LABELS,
        tree=editor.tree(editor.schema_for(doc, operations, edit, step), doc),
        draft=_serializer().dumps({"document": doc, "editing": edit, "step": step}), **context,
    )


def _validate(doc: dict[str, Any]) -> None:
    doc["model"]["metadata"]["updated_at"] = date.today().isoformat()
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
    return http.page("models.html", models=group_versions(http.api_json("GET", "/model")))


@blueprint.get("/models/edit")
def edit_model() -> str:
    """Ouvre un modèle existant ou un nouveau brouillon."""
    model_id = request.args.get("id")
    doc = (http.api_json("GET", f"/model/{quote(model_id, safe='')}", params={
        "version": request.args.get("version")
    })["document"] if model_id else editor.new_model())
    return _editor(doc, http.api_json("GET", "/model/operations"), bool(model_id))


@blueprint.post("/models/edit")
def submit_model() -> str | Response:
    """Met à jour l'étape courante, change d'étape, vérifie ou enregistre le brouillon."""
    operations = http.api_json("GET", "/model/operations")
    try:
        draft = _serializer().loads(request.form.get("draft", ""))
    except BadData as error:
        message = "Le brouillon n'est plus valide. Ouvrez à nouveau l'éditeur."
        raise http.APIError(400, [message]) from error
    previous, editing = draft["document"], draft["editing"]
    step = int(draft.get("step", 0))
    action = request.form.get("editor_action", "")
    doc = editor.read(
        editor.tree(editor.schema_for(previous, operations, editing, step), previous),
        request.form, action,
    )
    if editor.STEPS[step].key == "columns":
        editor.read_columns(doc, request.form)
    target = _target(action, step)
    if target is not None:
        return _editor(doc, operations, editing, target, step)
    if action not in ("validate", "save"):
        return _editor(doc, operations, editing, step)
    try:
        _validate(doc)
        if action == "save":
            http.api_json("PUT" if editing else "POST", "/model", json=doc)
            return http.redirect(".models")
    except http.APIError as error:
        return _editor(doc, operations, editing, _error_step(error, step), step,
                       errors=error.details)
    return _editor(doc, operations, editing, step, notice="Le modèle est valide.")
