"""Fonctions communes aux commandes des services Concordia."""
from __future__ import annotations

from typing import Any, NoReturn

import requests
import typer
from keyring.errors import NoKeyringError

from ..output import console
from .config.cli.token import KeyringAccessError, get_token
from .config.storage import load_config

HTTP_PREFIX = "http"


def exit_with_error(message: str) -> NoReturn:
    """Affiche une erreur et interrompt la commande.

    Args:
        message: Message à afficher.
    """
    console(error=True).print(message, style="red")
    raise typer.Exit(code=1)


def service_connection(service: str) -> tuple[str, str]:
    """Récupère l'adresse et le token d'un service.

    Args:
        service: Nom du service dont le port est utilisé.

    Returns:
        Adresse de base et token standard.
    """
    try:
        token = get_token("stdr")
    except (KeyringAccessError, NoKeyringError):
        exit_with_error("Impossible d'accéder au token standard du trousseau.")
    if not token:
        exit_with_error("Le token standard Concordia n'est pas configuré.")

    config = load_config()
    address = str(config["addresses"].get("core", "localhost"))
    port = int(config["ports"][service])
    return f"{HTTP_PREFIX}://{address}:{port}", token


def send_request(
    method: str, url: str, token: str, payload: dict[str, Any] | None
) -> requests.Response:
    """Envoie une requête authentifiée et vérifie son statut.

    Args:
        method: Méthode HTTP.
        url: Adresse de la requête.
        token: Token standard.
        payload: Données JSON éventuelles.

    Returns:
        Réponse HTTP valide.
    """
    response = requests.request(
        method,
        url,
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    response.raise_for_status()
    return response
