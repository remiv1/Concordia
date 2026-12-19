"""Commandes de gestion des modèles de réconciliation.

.. cli::
    - `concordia model template`: Génère un modèle vierge.
    - `concordia model create`: Crée un modèle depuis un fichier.
    - `concordia model update`: Met à jour un modèle existant.
    - `concordia model ls`: Liste les modèles enregistrés.
    - `concordia model get`: Affiche ou exporte un modèle.

.. functions::
    - `template`: Crée les fichiers de modèle de départ.
    - `create`: Crée un modèle depuis un document.
    - `update_model`: Met à jour un modèle depuis un document.
    - `list_models`: Affiche les modèles enregistrés.
    - `get_model`: Affiche ou exporte un modèle enregistré.

.. class::
    - `ModelLoader`: Charge les dates YAML comme des chaînes, comme en JSON.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import json
import sys
from importlib import resources
from pathlib import Path
from typing import Any, NoReturn, cast
from urllib.parse import quote, urlencode

import requests
import typer
import yaml
from rich.table import Table
from rich.text import Text
from rich.prompt import Prompt
from rich.syntax import Syntax

from ..output import console
from ._common import exit_with_error as _exit_with_error
from ._common import send_request, service_connection

model_app = typer.Typer(no_args_is_help=True, help="Gestion des modèles de réconciliation")

_INVALID_RESPONSE = "Réponse invalide du service Core."
_FORMAT_CONFLICT = "Choisissez un seul format : --json ou --yaml."
_STATUS_COLORS = {
    "DRAFT": "red",
    "TEST": "orange1",
    "SURVEY": "yellow",
    "AUTONOMOUS": "green",
}
class ModelLoader(yaml.SafeLoader): # pylint: disable=R0901
    """Charge les dates YAML comme des chaînes, comme en JSON."""


ModelLoader.yaml_implicit_resolvers = {
    character: [
        (tag, pattern)
        for tag, pattern in resolvers
        if tag != "tag:yaml.org,2002:timestamp"
    ]
    for character, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _format_validation_location(location: list[object]) -> str:
    """Convertit un emplacement de validation en chemin lisible.

    :param location: Éléments du chemin signalé par l'API.
    :type location: list[object]

    :returns: Chemin de champ avec indices entre crochets.
    :rtype: str
    """
    parts: list[str] = []
    for part in location:
        if part == "body":
            continue
        if isinstance(part, int):
            parts.append(f"[{part}]")
        else:
            parts.append(f".{part}" if parts else str(part))
    return "".join(parts) or "document"


def _format_validation_error(item: object) -> str | None:
    """Formate un diagnostic de validation reçu de l'API.

    :param item: Élément de diagnostic à convertir.
    :type item: object

    :returns: Message formaté ou ``None`` si le diagnostic est incomplet.
    :rtype: str | None
    """
    if not isinstance(item, dict):
        return None
    entry = cast(dict[str, object], item)
    message = entry.get("msg")
    location = entry.get("loc")
    if not isinstance(message, str) or not isinstance(location, list):
        return None
    path = _format_validation_location(cast(list[object], location))
    return f"- {path} : {message}"


def _format_validation_errors(detail: object) -> str:
    """Formate la liste des diagnostics renvoyés lors d'une validation.

    :param detail: Valeur de détail reçue dans la réponse HTTP.
    :type detail: object

    :returns: Message d'erreur récapitulant les diagnostics disponibles.
    :rtype: str
    """
    if not isinstance(detail, list):
        return "Modèle invalide : détails de validation indisponibles."
    messages: list[str] = []
    for item in cast(list[object], detail):
        message = _format_validation_error(item)
        if message is not None:
            messages.append(message)
    if messages:
        return "Modèle invalide :\n" + "\n".join(messages)
    return "Modèle invalide : détails de validation indisponibles."


def _handle_http_error(error: requests.HTTPError) -> NoReturn:
    """Convertit une erreur HTTP du service Core en erreur CLI.

    :param error: Erreur HTTP levée par la requête.
    :type error: requests.HTTPError

    :raises typer.Exit: Après affichage du message d'erreur.
    """
    status = error.response.status_code if error.response is not None else None
    detail = ""
    if error.response is not None:
        try:
            response_detail = error.response.json().get("detail", "")
            if status == 422 and not isinstance(response_detail, str):
                _exit_with_error(_format_validation_errors(response_detail))
            detail = json.dumps(response_detail, ensure_ascii=False)
        except (ValueError, AttributeError):
            pass
    _exit_with_error(f"Le service Core a renvoyé le statut HTTP {status}. {detail}")


def _request(method: str, path: str, payload: dict[str, Any] | None = None) -> object:
    """Envoie une requête authentifiée au service Core et décode sa réponse.

    :param method: Méthode HTTP à utiliser.
    :type method: str
    :param path: Chemin relatif de la ressource demandée.
    :type path: str
    :param payload: Corps JSON facultatif de la requête.
    :type payload: dict[str, Any] | None

    :returns: Réponse JSON décodée.
    :rtype: object

    :raises typer.Exit: Si la requête ou le décodage de la réponse échoue.
    """
    base_url, token = service_connection("core")
    try:
        response = send_request(method, f"{base_url}{path}", token, payload)
    except requests.Timeout:
        _exit_with_error("Délai dépassé lors de la requête au service Core.")
    except requests.ConnectionError:
        _exit_with_error("Service Core injoignable.")
    except requests.HTTPError as error:
        _handle_http_error(error)
    except requests.RequestException:
        _exit_with_error("Échec de la requête vers le service Core.")
    try:
        return response.json()
    except ValueError:
        _exit_with_error(_INVALID_RESPONSE)


def _write_template_files(files: list[tuple[Path, str]]) -> None:
    """Crée les fichiers de template sans écraser les fichiers existants.

    :param files: Chemins et contenus des fichiers à créer.
    :type files: list[tuple[Path, str]]

    :raises typer.Exit: Si l'écriture d'un fichier échoue.
    """
    created: list[Path] = []
    for path, content in files:
        try:
            with path.open("x", encoding="utf-8") as output:
                created.append(path)
                output.write(content)
        except OSError as error:
            reason = "Le fichier existe déjà" if isinstance(error, FileExistsError) \
                else "Impossible d'écrire le template"
            partial = f" Fichiers créés ou incomplets : {', '.join(map(str, created))}." \
                if created else ""
            _exit_with_error(f"{reason} : {path}.{partial}")


@model_app.command("template")
def template(
    output_path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
    json_file: bool = typer.Option(False, "--json", help="Génère un fichier JSON."),
    yaml_file: bool = typer.Option(False, "--yaml", help="Génère un fichier YAML."),
) -> None:
    """Génère un template de modèle dans le répertoire indiqué."""
    if json_file and yaml_file:
        raise typer.BadParameter(_FORMAT_CONFLICT)
    destination = output_path / ("model.json" if json_file else "model.yml")
    names = ["model.json" if json_file else "model.yml", "README.md"]
    for path in (output_path / name for name in names):
        if path.exists() or path.is_symlink():
            _exit_with_error(f"Le fichier existe déjà : {path}")
    try:
        templates = resources.files("concordia").joinpath("templates")
        files = [
            (output_path / name, templates.joinpath(name).read_text(encoding="utf-8"))
            for name in names
        ]
    except (OSError, UnicodeError) as error:
        _exit_with_error(f"Impossible de lire les ressources du template : {error}")
    _write_template_files(files)
    console().print(str(destination))
    console().print(str(output_path / "README.md"))


def _read_document(file_path: Path) -> dict[str, Any]:
    """Lit et valide la forme sérialisée d'un modèle YAML ou JSON.

    :param file_path: Chemin du fichier de modèle.
    :type file_path: Path

    :returns: Document décodé sous forme de dictionnaire à clés textuelles.
    :rtype: dict[str, Any]

    :raises typer.Exit: Si le format ou le contenu du fichier est invalide.
    """
    if file_path.suffix.lower() not in {".yaml", ".yml", ".json"}:
        _exit_with_error("Le fichier doit être au format YAML ou JSON.")
    try:
        content = file_path.read_text(encoding="utf-8")
        parsed: object = json.loads(content) \
            if file_path.suffix.lower() == ".json" \
            else yaml.load(content, Loader=ModelLoader)
        if not isinstance(parsed, dict):
            _exit_with_error("Le fichier doit contenir un objet de modèle.")
        document = cast(dict[object, Any], parsed)
        if not all(isinstance(key, str) for key in document):
            _exit_with_error("Le fichier doit contenir un objet de modèle.")
        json.dumps(document, allow_nan=False)
    except (OSError, ValueError, TypeError, yaml.YAMLError):
        _exit_with_error("Impossible de lire le fichier ou son contenu YAML/JSON est invalide.")
    return cast(dict[str, Any], document)


@model_app.command("create")
def create(
    file_path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    validate: bool = typer.Option(False, "--validate", help="Valide le document sans création."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Simule la création sans persistance."),
) -> None:
    """Crée un modèle depuis un fichier YAML ou JSON."""
    _submit_document(file_path, validate, dry_run, "POST")


@model_app.command("update")
def update_model(
    file_path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    validate: bool = typer.Option(
        False, "--validate", help="Valide le document sans modification."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Simule la modification sans persistance."
    ),
) -> None:
    """Met à jour un modèle depuis un fichier YAML ou JSON."""
    _submit_document(file_path, validate, dry_run, "PUT")


def _submit_document(file_path: Path, validate: bool, dry_run: bool, method: str) -> None:
    """Envoie un modèle au service Core pour validation, création ou mise à jour.

    :param file_path: Chemin du document de modèle à soumettre.
    :type file_path: Path
    :param validate: Vérifie le document sans le créer ni le modifier.
    :type validate: bool
    :param dry_run: Simule l'opération sans persistance.
    :type dry_run: bool
    :param method: Méthode HTTP de l'opération.
    :type method: str

    :raises typer.Exit: Si la réponse du service est invalide ou signale une erreur.
    """
    document = _read_document(file_path)
    path = "/model"
    if dry_run:
        path = "/model?dry_run=true"
    elif validate:
        path = "/model/validate"
        method = "POST"

    result = _request(method, path, document)
    if not isinstance(result, dict):
        _exit_with_error(_INVALID_RESPONSE)
    response_data = cast(dict[str, object], result)
    if validate and not dry_run:
        if response_data.get("valid") is not True:
            _exit_with_error(_INVALID_RESPONSE)
        console().print("Modèle valide.", style="green")
    else:
        model_id = response_data.get("id")
        if not isinstance(model_id, str) or not model_id:
            _exit_with_error(_INVALID_RESPONSE)
        console().print(model_id)


def _print_serialized(data: object, *, json_output: bool) -> None:
    """Affiche une valeur sérialisée en JSON ou en YAML.

    :param data: Valeur à sérialiser.
    :type data: object
    :param json_output: Sélectionne JSON si vrai, YAML sinon.
    :type json_output: bool
    """
    if json_output:
        typer.echo(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        typer.echo(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), nl=False)


@model_app.command("ls")
def list_models(
    json_output: bool = typer.Option(False, "--json", help="Affiche la liste en JSON."),
    yaml_output: bool = typer.Option(False, "--yaml", help="Affiche la liste en YAML."),
) -> None:
    """Liste les modèles enregistrés."""
    if json_output and yaml_output:
        raise typer.BadParameter(_FORMAT_CONFLICT)
    result = _request("GET", "/model")
    if not isinstance(result, list):
        _exit_with_error(_INVALID_RESPONSE)
    models = cast(list[object], result)
    if not all(
        isinstance(model, dict) and
        all(key in model for key in ("id", "name", "version", "status", "archived"))
        for model in models
    ):
        _exit_with_error(_INVALID_RESPONSE)
    if json_output or yaml_output:
        _print_serialized(models, json_output=json_output)
        return
    if not models:
        console().print("Aucun modèle enregistré.")
        return
    table = Table()
    for column in ("ID", "NOM", "VERSION", "STATUT", "ARCHIVÉ"):
        if column == "ID":
            table.add_column(column, style="cyan", no_wrap=True)
        elif column == "VERSION":
            table.add_column(column, style="green")
        else:
            table.add_column(column)
    for model in models:
        model_data = cast(dict[str, object], model)
        status = str(model_data["status"])
        table.add_row(
            str(model_data["id"]),
            str(model_data["name"]),
            str(model_data["version"]),
            Text(status, style=_STATUS_COLORS.get(status, "")),
            str(model_data["archived"]),
        )
    console().print(table)


def _fetch_model(path: str, selected_version: str | None) -> tuple[list[str], dict[str, Any]]:
    """Récupère un modèle et ses versions depuis le service Core.

    :param path: Chemin de la ressource modèle.
    :type path: str
    :param selected_version: Version précise à récupérer, ou ``None``.
    :type selected_version: str | None

    :returns: Versions disponibles et document correspondant.
    :rtype: tuple[list[str], dict[str, Any]]

    :raises typer.Exit: Si la réponse du service n'a pas la forme attendue.
    """
    query = f"?{urlencode({'version': selected_version})}" if selected_version is not None else ""
    result = _request("GET", path + query)
    if not isinstance(result, dict):
        _exit_with_error(_INVALID_RESPONSE)
    data = cast(dict[str, Any], result)
    versions: object = data.get("versions")
    document: object = data.get("document")
    if not isinstance(versions, list) or not versions or not isinstance(document, dict):
        _exit_with_error(_INVALID_RESPONSE)
    version_items = cast(list[object], versions)
    document_data = cast(dict[str, Any], document)
    info: object = document_data.get("model")
    if (
        not all(isinstance(item, str) and item for item in version_items)
        or not isinstance(info, dict)
    ):
        _exit_with_error(_INVALID_RESPONSE)
    model_info = cast(dict[str, object], info)
    actual_version = model_info.get("version")
    if actual_version not in version_items or (
        selected_version is not None and actual_version != selected_version
    ):
        _exit_with_error(_INVALID_RESPONSE)
    return cast(list[str], version_items), document_data


@model_app.command("get")
def get_model(
    model_id: str = typer.Argument(..., help="Identifiant du modèle."),
    version: str | None = typer.Option(None, "--version", help="Version du modèle."),
    json_output: bool = typer.Option(False, "--json", help="Affiche le document en JSON."),
    yaml_output: bool = typer.Option(False, "--yaml", help="Affiche le document en YAML."),
) -> None:
    """Affiche ou exporte un modèle enregistré."""
    if json_output and yaml_output:
        raise typer.BadParameter(_FORMAT_CONFLICT)
    path = f"/model/{quote(model_id, safe='')}"
    versions, document = _fetch_model(path, version)
    if version is None and len(versions) > 1 and sys.stdin.isatty():
        selected = Prompt.ask(
            "Choisissez une version",
            choices=versions,
            default=document["model"]["version"],
            console=console(error=True),
        )
        if selected != document["model"]["version"]:
            _, document = _fetch_model(path, selected)
    if json_output or yaml_output:
        _print_serialized(document, json_output=json_output)
    else:
        content = json.dumps(document, ensure_ascii=False, indent=2)
        console().print(Syntax(content, "json", word_wrap=True))
