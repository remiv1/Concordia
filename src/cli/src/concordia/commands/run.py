"""Commandes de lancement et de consultation des rapprochements."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, cast
from uuid import UUID

import requests
import typer

from ._common import exit_with_error, send_request, service_connection

run_app = typer.Typer(no_args_is_help=True, help="Lancement et consultation des runs.")

_INVALID_RESPONSE = "Réponse invalide du service Core."
_STATUSES = ("pending", "running", "completed", "failed")


def _http_error(error: requests.HTTPError) -> str:
    response = error.response
    if response is None:
        return "Erreur HTTP du service Core."
    message = f"Le service Core a renvoyé le statut HTTP {response.status_code}."
    try:
        body: object = response.json()
    except ValueError:
        return message
    match body:
        case {"detail": {"code": "run_not_completed", "status": str() as run_status}}:
            return f"Les résultats du run ne sont pas disponibles (statut : {run_status})."
        case {"detail": str() as detail}:
            return f"{message} {detail}"
        case _:
            return message


def _request(
    method: str, path: str, payload: dict[str, str] | None = None
) -> dict[str, object]:
    base_url, token = service_connection("core")
    try:
        response = send_request(method, f"{base_url}{path}", token, payload)
    except requests.HTTPError as error:
        exit_with_error(_http_error(error))
    except requests.RequestException:
        exit_with_error("Impossible de joindre le service Core.")
    try:
        data: object = response.json()
    except ValueError:
        exit_with_error(_INVALID_RESPONSE)
    if not isinstance(data, dict):
        exit_with_error(_INVALID_RESPONSE)
    return cast(dict[str, object], data)


@run_app.command("start")
def start(
    model_id: Annotated[str, typer.Argument(help="Identifiant du modèle.")],
    data: Annotated[str, typer.Argument(help="Deux UUID Bronze : GAUCHE,DROITE.")],
    model_version: Annotated[
        str | None, typer.Option(help="Version à utiliser (par défaut : dernière non archivée).")
    ] = None,
) -> None:
    """Inscrit un run et affiche son identifiant."""
    try:
        left, right = (UUID(value.strip()) for value in data.split(","))
    except ValueError:
        exit_with_error("Indiquez exactement deux UUID Bronze au format GAUCHE,DROITE.")
    payload = {
        "model_id": model_id,
        "left_bronze_id": str(left),
        "right_bronze_id": str(right),
    }
    if model_version is not None:
        payload["model_version"] = model_version
    run_id = _request("POST", "/run", payload).get("id")
    if not isinstance(run_id, str):
        exit_with_error(_INVALID_RESPONSE)
    try:
        parsed_id = UUID(run_id)
    except ValueError:
        exit_with_error(_INVALID_RESPONSE)
    typer.echo(str(parsed_id))


@run_app.command("status")
def status(run_id: Annotated[UUID, typer.Argument(help="Identifiant du run.")]) -> None:
    """Affiche l'état du run et son éventuelle erreur en JSON."""
    data = _request("GET", f"/run/{run_id}")
    if data.get("id") != str(run_id) or data.get("status") not in _STATUSES:
        exit_with_error(_INVALID_RESPONSE)
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


@run_app.command("results")
def results(
    run_id: Annotated[UUID, typer.Argument(help="Identifiant du run.")],
    output: Annotated[Path | None, typer.Option(help="Nouveau fichier JSON.")] = None,
) -> None:
    """Affiche ou enregistre les résultats d'un run terminé."""
    data = _request("GET", f"/run/{run_id}/results")
    if (
        not isinstance(data.get("decisions"), list)
        or not all(
            isinstance(count, int) and not isinstance(count, bool)
            for count in (data.get("matches"), data.get("ambiguous"))
        )
    ):
        exit_with_error(_INVALID_RESPONSE)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if output is None:
        typer.echo(text)
        return
    try:
        with output.open("x", encoding="utf-8") as file:
            file.write(text + "\n")
    except FileExistsError:
        exit_with_error(f"Le fichier existe déjà : {output}")
    except OSError as error:
        exit_with_error(f"Impossible d'écrire le fichier {output} : {error}")
