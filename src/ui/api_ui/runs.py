"""Routes Flask des exécutions et de l'audit."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID

from flask import Blueprint, Response, request
from werkzeug.datastructures import FileStorage

from . import http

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
    return http.page("new_run.html", models=[
        item for item in http.api_json("GET", "/model") if not item["archived"]
    ])


def _selected_model() -> tuple[str, str]:
    try:
        data: object = json.loads(request.form.get("model", ""))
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
    model_id, version = _selected_model()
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
    return http.page("run.html", run=data, results=(
        http.api_json("GET", f"/run/{run_id}/results") if data["status"] == "completed" else None
    ))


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
