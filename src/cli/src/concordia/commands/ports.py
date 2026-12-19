"""Soumission de fichiers aux ports de service Concordia.

.. cli::
    - `concordia ports input left`: Soumet un fichier pour le côté gauche.
    - `concordia ports input right`: Soumet un fichier pour le côté droit.

.. functions::
    - `submit_left`: Soumet les données du côté gauche.
    - `submit_right`: Soumet les données du côté droit.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from typing import Literal
from uuid import UUID

import requests
import typer

from ..output import console
from ._common import exit_with_error as _exit_with_error
from ._common import send_request, service_connection

ports_app = typer.Typer(no_args_is_help=True, help="Envoi de données aux services Concordia")
input_app = typer.Typer(no_args_is_help=True, help="Soumission d'un input")

_HTTP_ERROR_MESSAGES = {
    401: "Token standard invalide. Vérifiez qu'il correspond à CONCORDIA_BEARER_TOKEN du service input.", # pylint: disable=C0301
    403: "Le token standard n'est pas autorisé à soumettre des inputs.",
    404: "La route de soumission input est introuvable sur ce service.",
    422: "Le service input a rejeté le fichier ou ses métadonnées (format ou contenu).",
    429: "Le service input limite temporairement les soumissions. Réessayez plus tard.",
    500: "Le service input a rencontré une erreur interne.",
    502: "Le service input est momentanément indisponible (erreur de passerelle).",
    503: "Le service input est momentanément indisponible.",
    504: "Le service input n'a pas répondu à temps.",
}


def _resolve_format(selected_formats: tuple[tuple[str, bool], ...]) -> str:
    """Détermine l'unique format choisi pour le fichier soumis.

    :param selected_formats: Couples de formats et indicateurs de sélection.
    :type selected_formats: tuple[tuple[str, bool], ...]

    :returns: Nom du format activé.
    :rtype: str

    :raises typer.BadParameter: Si aucun format ou plusieurs formats sont sélectionnés.
    """
    selected = [format_file for format_file, enabled in selected_formats if enabled]
    if len(selected) != 1:
        raise typer.BadParameter(
            "Indiquez une seule option de format : --xlsx, --csv ou --json."
        )
    return selected[0]


def _submit_input( # pylint: disable=R0914
    file_path: Path,
    side: Literal["left", "right"],
    selected_formats: tuple[tuple[str, bool], ...],
) -> None:
    """Soumet un fichier au service Input pour l'un des deux côtés.

    :param file_path: Chemin du fichier à transmettre.
    :type file_path: Path
    :param side: Côté auquel associer les données.
    :type side: Literal["left", "right"]
    :param selected_formats: Formats possibles et indicateurs de sélection.
    :type selected_formats: tuple[tuple[str, bool], ...]

    :raises typer.Exit: Si la lecture, la requête ou la réponse échoue.
    """
    format_file = _resolve_format(selected_formats)
    try:
        file_data = file_path.read_bytes()
    except OSError:
        _exit_with_error(f"Impossible de lire le fichier : {file_path}")

    base_url, token = service_connection("input")
    payload = {
        "metadata": {
            "side": side,
            "format_file": format_file,
            "source_sha256": sha256(file_data).hexdigest(),
        },
        "data": b64encode(file_data).decode("ascii"),
    }

    try:
        response = send_request("POST", f"{base_url}/input/submit", token, payload)
    except requests.Timeout:
        _exit_with_error("Délai dépassé lors de la soumission de l'input.")
    except requests.ConnectionError:
        _exit_with_error("Service input injoignable.")
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else None
        if status is None:
            _exit_with_error("Le service input a renvoyé une erreur HTTP de statut inconnu.")
        message = _HTTP_ERROR_MESSAGES.get(status, "Erreur HTTP non détaillée.")
        _exit_with_error(f"Le service input a renvoyé le statut HTTP {status}. {message}")
    except requests.RequestException:
        _exit_with_error("Échec de la requête vers le service input.")

    try:
        response_data = response.json()
        input_id = UUID(response_data["id"])
    except (ValueError, KeyError, TypeError):
        _exit_with_error("Réponse invalide du service input.")

    console().print(str(input_id))


@input_app.command("left")
def submit_left(
    file_path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    xlsx: bool = typer.Option(False, "--xlsx", help="Interprète le fichier au format XLSX."),
    csv: bool = typer.Option(False, "--csv", help="Interprète le fichier au format CSV."),
    json_file: bool = typer.Option(False, "--json", help="Interprète le fichier au format JSON."),
) -> None:
    """Soumet un fichier comme input gauche."""
    _submit_input(
        file_path,
        "left",
        (("xlsx", xlsx), ("csv", csv), ("json", json_file)),
    )


@input_app.command("right")
def submit_right(
    file_path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    xlsx: bool = typer.Option(False, "--xlsx", help="Interprète le fichier au format XLSX."),
    csv: bool = typer.Option(False, "--csv", help="Interprète le fichier au format CSV."),
    json_file: bool = typer.Option(False, "--json", help="Interprète le fichier au format JSON."),
) -> None:
    """Soumet un fichier comme input droit."""
    _submit_input(
        file_path,
        "right",
        (("xlsx", xlsx), ("csv", csv), ("json", json_file)),
    )


ports_app.add_typer(input_app, name="input")
