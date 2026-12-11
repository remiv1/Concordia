"""Commandes de gestion des modèles de réconciliation."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, NoReturn, cast

import requests
import typer
import yaml
from keyring.errors import NoKeyringError

from .config.cli.token import KeyringAccessError, get_token
from .config.storage import load_config

model_app = typer.Typer(no_args_is_help=True, help="Gestion des modèles de réconciliation")

_PROTOCOL = "http"
_INVALID_RESPONSE = "Réponse invalide du service Core."
_TEMPLATE: dict[str, Any] = {
    "model": {
        "id": None,
        "name": "",
        "description": "",
        "version": "0.1.0",
        "status": "DRAFT",
        "archived": False,
        "metadata": {"manager": "", "author": "", "created_at": "", "updated_at": ""},
    },
    "sources": {
        "left": {"name": "", "description": "", "fields": [{"name": "", "type": ""}]},
        "right": {"name": "", "description": "", "fields": [{"name": "", "type": ""}]},
    },
    "transformations": [],
    "mapping": [],
    "rules": [],
    "decision_policy": {},
    "test_report": [],
}


class ModelLoader(yaml.SafeLoader):
    """Charge les dates YAML comme des chaînes, comme en JSON."""


ModelLoader.yaml_implicit_resolvers = {
    character: [
        (tag, pattern)
        for tag, pattern in resolvers
        if tag != "tag:yaml.org,2002:timestamp"
    ]
    for character, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _exit_with_error(message: str) -> NoReturn:
    typer.echo(message, err=True)
    raise typer.Exit(code=1)


def _request(method: str, path: str, payload: dict[str, Any] | None = None) -> object:
    try:
        token = get_token("stdr")
    except (KeyringAccessError, NoKeyringError):
        _exit_with_error("Impossible d'accéder au token standard du trousseau.")
    if not token:
        _exit_with_error("Le token standard Concordia n'est pas configuré.")
    config = load_config()
    address = str(config["addresses"].get("core", "localhost"))
    port = int(config["ports"]["core"])
    try:
        response = requests.request(
            method,
            f"{_PROTOCOL}://{address}:{port}{path}",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=30,
        )
        response.raise_for_status()
    except requests.Timeout:
        _exit_with_error("Délai dépassé lors de la requête au service Core.")
    except requests.ConnectionError:
        _exit_with_error("Service Core injoignable.")
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else None
        detail = ""
        if error.response is not None:
            try:
                detail = json.dumps(error.response.json().get("detail", ""), ensure_ascii=False)
            except (ValueError, AttributeError):
                pass
        _exit_with_error(f"Le service Core a renvoyé le statut HTTP {status}. {detail}")
    except requests.RequestException:
        _exit_with_error("Échec de la requête vers le service Core.")
    try:
        return response.json()
    except ValueError:
        _exit_with_error(_INVALID_RESPONSE)


@model_app.command("template")
def template(
    output_path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
    json_file: bool = typer.Option(False, "--json", help="Génère un fichier JSON."),
    yaml_file: bool = typer.Option(False, "--yaml", help="Génère un fichier YAML."),
) -> None:
    """Génère un template de modèle dans le répertoire indiqué."""
    if json_file and yaml_file:
        raise typer.BadParameter("Choisissez un seul format : --json ou --yaml.")
    destination = output_path / ("model.json" if json_file else "model.yml")
    content = (
        json.dumps(_TEMPLATE, ensure_ascii=False, indent=2) + "\n"
        if json_file else yaml.safe_dump(_TEMPLATE, allow_unicode=True, sort_keys=False)
    )
    try:
        with destination.open("x", encoding="utf-8") as output:
            output.write(content)
    except FileExistsError:
        _exit_with_error(f"Le fichier existe déjà : {destination}")
    except OSError:
        _exit_with_error(f"Impossible d'écrire le template : {destination}")
    typer.echo(str(destination))


def _read_document(file_path: Path) -> dict[str, Any]:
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
    document = _read_document(file_path)
    path = "/model"
    if dry_run:
        path = "/model?dry_run=true"
    elif validate:
        path = "/model/validate"

    result = _request("POST", path, document)
    if not isinstance(result, dict):
        _exit_with_error(_INVALID_RESPONSE)
    response_data = cast(dict[str, object], result)
    if validate and not dry_run:
        if response_data.get("valid") is not True:
            _exit_with_error(_INVALID_RESPONSE)
        typer.echo("Modèle valide.")
    else:
        model_id = response_data.get("id")
        if not isinstance(model_id, str) or not model_id:
            _exit_with_error(_INVALID_RESPONSE)
        typer.echo(model_id)


@model_app.command("ls")
def list_models() -> None:
    """Liste les modèles enregistrés."""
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
    if not models:
        typer.echo("Aucun modèle enregistré.")
        return
    typer.echo("ID\tNOM\tVERSION\tSTATUT\tARCHIVÉ")
    for model in models:
        model_data = cast(dict[str, object], model)
        typer.echo(
            f"{model_data['id']}\t{model_data['name']}\t{model_data['version']}\t"
            f"{model_data['status']}\t{model_data['archived']}"
        )
