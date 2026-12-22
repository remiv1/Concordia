"""Routes Flask des exécutions et de l'audit."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import UUID

from flask import Blueprint, Response, request
from werkzeug.datastructures import FileStorage

from . import http, report
from .models import group_versions

blueprint = Blueprint("runs", __name__)


def _import_file(file: FileStorage, side: str) -> str:
    suffix = Path(file.filename or "").suffix.lower().removeprefix(".")
    if suffix not in {"csv", "xlsx", "json"}:
        raise http.APIError(422, ["Sélectionnez un fichier CSV, XLSX ou JSON pour chaque source."])
    data = file.read()
    return http.api_json("POST", "/input/submit", "input", json={
        "metadata": {
            "side": side,
            "format_file": suffix,
            "source_sha256": sha256(data).hexdigest(),
        },
        "data": b64encode(data).decode("ascii"),
    })["id"]


@blueprint.get("/")
def runs() -> str:
    """Affiche les exécutions, avec leur filtre et leur pagination."""
    status = request.args.get("status", "")
    offset = request.args.get("offset", "0")
    params = {"limit": 20, "offset": offset}
    if status:
        params["status"] = status
    data = http.api_json("GET", "/run", params=params)
    return http.page("runs.html", page=data, status=status)


@blueprint.get("/runs/new")
def new_run() -> str:
    """Affiche le formulaire de lancement."""
    models = [
        item for item in http.api_json("GET", "/model")
        if not item["archived"] and item["status"] != "DRAFT"
    ]
    selected = None
    sources = None
    value = request.args.get("model", "")
    if value:
        model_id, version = _selected_model(value)
        selected = next(
            (item for item in models if item["id"] == model_id and item["version"] == version),
            None,
        )
        if selected is None:
            raise http.APIError(422, ["Choisissez un modèle et une version disponibles."])
        document = http.api_json(
            "GET", f"/model/{quote(model_id, safe='')}", params={"version": version},
        )["document"]
        sources = document["sources"]
    return http.page(
        "new_run.html", models=group_versions(models), selected=selected, sources=sources,
    )


def _selected_model(value: str) -> tuple[str, str]:
    try:
        data: object = json.loads(value)
    except ValueError as error:
        raise http.APIError(422, ["Choisissez un modèle."]) from error
    match data:
        case [str() as model_id, str() as version] if model_id and version:
            return model_id, version
        case _:
            raise http.APIError(422, ["Choisissez un modèle."])


@blueprint.post("/runs/new")
def start_run() -> Response:
    """Importe les deux fichiers et lance une exécution."""
    model_id, version = _selected_model(request.form.get("model", ""))
    models = [
        item for item in http.api_json("GET", "/model")
        if not item["archived"] and item["status"] != "DRAFT"
    ]
    if not any(
        item["id"] == model_id and item["version"] == version
        for item in models
    ):
        raise http.APIError(422, ["Choisissez une version de modèle utilisable."])
    if not all(name in request.files for name in ("left", "right")):
        raise http.APIError(422, ["Sélectionnez vos deux fichiers."])
    run_data = http.api_json("POST", "/run", json={
        "model_id": model_id, "model_version": version,
        "left_bronze_id": _import_file(request.files["left"], "left"),
        "right_bronze_id": _import_file(request.files["right"], "right"),
    })
    return http.redirect(".run", run_id=run_data["id"])


@blueprint.get("/runs/<uuid:run_id>")
def run(run_id: UUID) -> str:
    """Affiche l'état et les résultats d'une exécution."""
    data = http.api_json("GET", f"/run/{run_id}")
    results = None
    test_report = None
    report_error = None
    if data["status"] == "completed":
        results = http.api_json("GET", f"/run/{run_id}/results")
        try:
            test_report = _report(data, results)
        except ValueError as error:
            report_error = str(error)
    return http.page(
        "run.html", run=data, results=results, test_report=test_report, report_error=report_error,
        decisions=report.sorted_decisions(results) if results is not None else [],
        decision_labels=report.DECISION_LABELS, rule_labels=report.RULE_LABELS,
    )


@blueprint.post("/runs/<uuid:run_id>/decisions/<int:candidate_index>/review")
def review_candidate(run_id: UUID, candidate_index: int) -> Response:
    """Transmet une décision humaine sur une proposition ambiguë."""
    revision = request.form.get("revision", "")
    if not revision.isdecimal():
        raise http.APIError(400, ["Actualisez le run avant de soumettre votre décision."])
    reason = request.form.get("reason", "").strip()
    http.api_json("POST", f"/run/{run_id}/reviews", json={
        "candidate_index": candidate_index,
        "action": request.form.get("action", ""),
        "reason": reason or None,
        "expected_revision": int(revision),
    })
    return http.redirect(".run", run_id=run_id)


def _report(data: dict[str, Any], results: dict[str, Any]) -> report.Report | None:
    settings = http.api_json("GET", f"/run/{data['id']}/report-settings")
    return report.build_report(data, results, settings)


@blueprint.get("/runs/<uuid:run_id>/report")
def download_report(run_id: UUID) -> Response:
    """Télécharge le rapport de test au format sélectionné."""
    format_ = request.args.get("format", "markdown")
    if format_ not in ("markdown", "pdf"):
        raise http.APIError(422, ["Choisissez le format Markdown ou PDF."])
    data = http.api_json("GET", f"/run/{run_id}")
    if data["status"] != "completed":
        raise http.APIError(409, ["Le rapport est disponible après la fin de l'exécution."])
    results = http.api_json("GET", f"/run/{run_id}/results")
    try:
        test_report = _report(data, results)
    except ValueError as error:
        raise http.APIError(422, [str(error)]) from error
    if test_report is None:
        raise http.APIError(404, ["Aucun rapport de test n'est activé pour cette exécution."])
    content, content_type, extension = (
        (report.markdown(test_report), "text/markdown; charset=utf-8", "md")
        if format_ == "markdown"
        else (report.pdf(test_report), "application/pdf", "pdf")
    )
    return Response(content, content_type=content_type, headers={
        "Content-Disposition": f'attachment; filename="rapport-{run_id}.{extension}"'
    })


@blueprint.post("/runs/<uuid:run_id>/<any(cancel,retry):action>")
def transition(run_id: UUID, action: str) -> Response:
    """Annule ou relance l'exécution."""
    http.api_json("POST", f"/run/{run_id}/{action}")
    return http.redirect(".run", run_id=run_id)


@blueprint.get("/runs/<uuid:run_id>/export/<any(csv,json,sql):format_>")
def export(run_id: UUID, format_: str) -> Response:
    """Télécharge les résultats dans le format demandé."""
    response = http.api("GET", f"/output/{run_id}/export", "output", params={"format": format_})
    return Response(response.content, content_type=response.headers["Content-Type"], headers={
        "Content-Disposition": f'attachment; filename="rapprochement-{run_id}.{format_}"'
    })


@blueprint.get("/audit/<uuid:bronze_id>")
def audit(bronze_id: UUID) -> str:
    """Affiche l'audit de la source."""
    return http.page("audit.html", audit=http.api_json("GET", f"/run/bronze/{bronze_id}/audit"))
