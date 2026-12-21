"""Fonctions communes aux commandes des services Concordia.

.. functions::
    - `exit_with_error`: Affiche une erreur et interrompt la commande.
    - `service_connection`: Récupère l'adresse et le jeton d'un service configuré.
    - `send_request`: Envoie une requête HTTP authentifiée.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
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

    :param message: Message à afficher avant d'interrompre la commande.
    :type message: str

    :raises typer.Exit: Interrompt la commande avec un code de sortie non nul.
    """
    console(error=True).print(message, style="red")
    raise typer.Exit(code=1)


def service_connection(service: str) -> tuple[str, str]:
    """Récupère l'adresse et le token d'un service.

    :param service: Nom du service dont le port est utilisé.
    :type service: str

    :returns: Adresse de base et token standard.
    :rtype: tuple[str, str]

    :raises typer.Exit: Si le token ou la configuration du service est indisponible.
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
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None,
    *,
    timeout: int = 30,
) -> requests.Response:
    """Envoie une requête authentifiée et vérifie son statut.

    :param method: Méthode HTTP.
    :type method: str
    :param url: Adresse complète de la requête.
    :type url: str
    :param token: Jeton standard d'authentification.
    :type token: str
    :param payload: Données JSON éventuelles.
    :type payload: dict[str, Any] | None
    :param timeout: Délai maximal d'attente en secondes.
    :type timeout: int

    :returns: Réponse HTTP après vérification de son statut.
    :rtype: requests.Response

    :raises requests.RequestException: Si la requête échoue ou renvoie un statut d'erreur.
    """
    response = requests.request(
        method,
        url,
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
        timeout=timeout,
    )
    response.raise_for_status()
    return response
