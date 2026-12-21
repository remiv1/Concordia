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
    method: str, path: str, payload: dict[str, str | bool] | None = None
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
    force: Annotated[
        bool, typer.Option("--force", help="Supprime la limite de candidats pour ce run.")
    ] = False,
) -> None:
    """Inscrit un run et affiche son identifiant."""
    try:
        left, right = (UUID(value.strip()) for value in data.split(","))
    except ValueError:
        exit_with_error("Indiquez exactement deux UUID Bronze au format GAUCHE,DROITE.")
    payload: dict[str, str | bool] = {
        "model_id": model_id,
        "left_bronze_id": str(left),
        "right_bronze_id": str(right),
    }
    if model_version is not None:
        payload["model_version"] = model_version
    if force:
        payload["force"] = True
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


@run_app.command("ls")
def list_runs(
    limit: Annotated[int, typer.Option("--limit", min=1, max=500, help="Nombre de runs.")] = 50,
    offset: Annotated[int, typer.Option("--offset", min=0, help="Décalage.")] = 0,
    status_filter: Annotated[
        str | None,
        typer.Option("--status", help="Filtre : pending, running, completed ou failed."),
    ] = None,
) -> None:
    """Liste une page de runs."""
    if status_filter is not None and status_filter not in _STATUSES:
        exit_with_error("Statut invalide : pending, running, completed ou failed.")
    query = f"/run?limit={limit}&offset={offset}"
    if status_filter is not None:
        query += f"&status={status_filter}"
    data = _request("GET", query)
    if (
        not isinstance(data.get("items"), list)
        or not isinstance(data.get("total"), int)
        or not isinstance(data.get("limit"), int)
        or not isinstance(data.get("offset"), int)
    ):
        exit_with_error(_INVALID_RESPONSE)
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


@run_app.command("cancel")
def cancel(run_id: Annotated[UUID, typer.Argument(help="Identifiant du run.")]) -> None:
    """Annule un run encore en attente."""
    data = _request("POST", f"/run/{run_id}/cancel")
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


@run_app.command("retry")
def retry(run_id: Annotated[UUID, typer.Argument(help="Identifiant du run.")]) -> None:
    """Relance un run échoué."""
    data = _request("POST", f"/run/{run_id}/retry")
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


@run_app.command("audit")
def audit(
    bronze_id: Annotated[UUID, typer.Argument(help="Identifiant du jeu Bronze.")],
    output: Annotated[Path | None, typer.Option(help="Nouvelle sortie JSON.")] = None,
) -> None:
    """Affiche ou enregistre l'audit des transformations d'un Bronze."""
    data = _request("GET", f"/run/bronze/{bronze_id}/audit")
    if (
        data.get("bronze_id") != str(bronze_id)
        or not isinstance(data.get("audits"), list)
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
        exit_with_error(f"Impossible d'écrire le fichier : {error}")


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


@run_app.command("export")
def export(
    run_id: Annotated[UUID, typer.Argument(help="Identifiant du run.")],
    csv: Annotated[bool, typer.Option("--csv", help="Export CSV.")] = False,
    json_file: Annotated[bool, typer.Option("--json", help="Export JSON.")] = False,
    sql: Annotated[bool, typer.Option("--sql", help="Export SQL.")] = False,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Nouveau fichier de destination."),
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Autorise un export supérieur à 100 Mio.")
    ] = False,
) -> None:
    """Télécharge les opérations d'un run depuis le service Output."""
    formats = [
        name for name, enabled in (("csv", csv), ("json", json_file), ("sql", sql))
        if enabled
    ]
    if len(formats) != 1:
        exit_with_error("Indiquez exactement un format : --csv, --json ou --sql.")
    if output is None:
        exit_with_error("Indiquez un fichier de destination avec --output.")
    if output.exists():
        exit_with_error(f"Le fichier existe déjà : {output}")
    base_url, token = service_connection("output")
    force_query = "true" if force else "false"
    try:
        response = send_request(
            "GET",
            f"{base_url}/output/{run_id}/export?format={formats[0]}&force={force_query}",
            token,
            None,
        )
    except requests.HTTPError as error:
        response = error.response
        detail = ""
        if response is not None:
            try:
                detail = str(response.json().get("detail", ""))
            except (ValueError, AttributeError):
                detail = ""
        exit_with_error(f"Échec de l'export Output : {detail or str(error)}")
    except requests.RequestException as error:
        exit_with_error(f"Impossible de joindre le service Output : {error}")
    try:
        with output.open("xb") as file:
            file.write(response.content)
    except FileExistsError:
        exit_with_error(f"Le fichier existe déjà : {output}")
    except OSError as error:
        exit_with_error(f"Impossible d'écrire le fichier {output} : {error}")
    typer.echo(f"Export {formats[0].upper()} enregistré : {output}")
