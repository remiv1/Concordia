"""Gestion du token de configuration pour la CLI Concordia."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Literal

import keyring
from keyring.errors import NoKeyringError, PasswordDeleteError
import typer

from ....output import console
from ..elevation import is_windows, is_macos

TokenID = Literal["stdr", "cnfg"]
KEYRING_SERVICE_ENV = "CONCORDIA_KEYRING_SERVICE"
DEFAULT_KEYRING_SERVICE = "concordia-cli"


def _keyring_service() -> str:
    return os.environ.get(KEYRING_SERVICE_ENV, DEFAULT_KEYRING_SERVICE)


def _delete_keyring_password(token_id: TokenID) -> None:
    try:
        keyring.delete_password(_keyring_service(), token_id)
    except PasswordDeleteError:
        pass


def _local_keyring_request(
    action: str,
    token_id: TokenID,
    token: str | None,
) -> str | None:
    if action == "set":
        if token is None:
            raise ValueError("Le token est requis.")
        keyring.set_password(_keyring_service(), token_id, token)
        return None
    if action == "delete":
        _delete_keyring_password(token_id)
        return None
    return keyring.get_password(_keyring_service(), token_id)


class KeyringAccessError(RuntimeError):
    """Signale que le trousseau n'a pas pu être utilisé"""


token_app = typer.Typer(
    no_args_is_help=True,
    help="Gestion du token de configuration pour la CLI Concordia"
)

def _keyring_request(
    action: str,
    token_id: TokenID,
    token: str | None = None,
) -> str | None:
    request: dict[str, str] = {
        "action": action,
        "token_id": token_id,
    }

    if token is not None:
        request["token"] = token

    original_uid = os.environ.get("CONCORDIA_ORIGINAL_UID")

    if is_windows() or original_uid is None:
        return _local_keyring_request(action, token_id, token)

    if is_macos():
        raise RuntimeError(
            "Le trousseau macOS n'est pas encore pris en charge après élévation."
        )

    runtime_dir = os.environ.get(
        "CONCORDIA_XDG_RUNTIME_DIR",
        f"/run/user/{original_uid}",
    )
    bus_address = os.environ.get(
        "CONCORDIA_DBUS_SESSION_BUS_ADDRESS",
        f"unix:path={runtime_dir}/bus",
    )
    command = [
        "runuser",
        "-u",
        original_uid,
        "--",
        "env",
        f"HOME={os.environ.get('CONCORDIA_ORIGINAL_HOME', '')}",
        f"XDG_RUNTIME_DIR={runtime_dir}",
        f"DBUS_SESSION_BUS_ADDRESS={bus_address}",
        f"{KEYRING_SERVICE_ENV}={_keyring_service()}",
        sys.executable,
        "-m",
        "concordia.commands.config.keyring_helper",
    ]

    result = subprocess.run(
        command,
        input=json.dumps(request),
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise KeyringAccessError(
            result.stderr.strip() or "Échec de l'accès au trousseau."
        )

    response: dict[str, object] = json.loads(result.stdout)
    value = response.get("token")
    if value is not None and not isinstance(value, str):
        raise RuntimeError("Réponse invalide du helper de trousseau.")
    return value


def set_token(token: str, token_id: TokenID) -> None:
    """Enregistre le token dans le gestionnaire de clés."""
    _keyring_request("set", token_id=token_id, token=token)


def get_token(token_id: TokenID) -> str | None:
    """Récupère le token depuis le gestionnaire de clés."""
    return _keyring_request("get", token_id=token_id)


def delete_token(token_id: TokenID) -> None:
    """Supprime le token du gestionnaire de clés s'il existe."""
    _keyring_request("delete", token_id=token_id)


def _prompt_token(token_id: TokenID) -> None:
    token = typer.prompt(
        f"Entrez le token Concordia ({token_id})",
        hide_input=True,
        confirmation_prompt=True,
    )
    if not token:
        raise typer.BadParameter("Le token ne peut pas être vide.")

    try:
        set_token(token, token_id=token_id)
    except (KeyringAccessError, NoKeyringError) as error:
        raise typer.BadParameter("Impossible d'accéder au trousseau utilisateur.") from error
    console().print(f"Token {token_id} enregistré avec succès.", style="green")


@token_app.command("stdr")
def prompt_standard_token() -> None:
    """Définit le token standard."""
    _prompt_token("stdr")


@token_app.command("cnfg")
def prompt_config_token() -> None:
    """Définit le token de l'API de configuration."""
    _prompt_token("cnfg")
