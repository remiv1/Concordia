"""Accès interne au trousseau de l'utilisateur pour la CLI Concordia.

.. functions::
    - `main`: Traite une requête JSON lue sur l'entrée standard.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import json
import os
import sys

import keyring
from keyring.errors import PasswordDeleteError

KEYRING_SERVICE_ENV = "CONCORDIA_KEYRING_SERVICE"
DEFAULT_KEYRING_SERVICE = "concordia-cli"


def _keyring_service() -> str:
    """Renvoie le nom du service utilisé dans le trousseau."""
    return os.environ.get(KEYRING_SERVICE_ENV, DEFAULT_KEYRING_SERVICE)


def main() -> None:
    """Traite une requête JSON lue sur l'entrée standard."""
    request: dict[str, object] = json.load(sys.stdin)
    action = request.get("action")
    token_id = request.get("token_id")
    if not isinstance(token_id, str) or token_id not in {"stdr", "cnfg"}:
        raise ValueError("Le token_id doit être 'stdr' ou 'cnfg'.")

    if action == "set":
        token = request.get("token")
        if not isinstance(token, str) or not token:
            raise ValueError("Le token fourni est invalide.")
        keyring.set_password(_keyring_service(), token_id, token)
        response = {"ok": True}
    elif action == "get":
        response = {
            "token": keyring.get_password(_keyring_service(), token_id)
        }
    elif action == "delete":
        try:
            keyring.delete_password(_keyring_service(), token_id)
        except PasswordDeleteError:
            pass
        response = {"ok": True}
    else:
        raise ValueError(f"Action de trousseau inconnue: {action}")

    json.dump(response, sys.stdout)

if __name__ == "__main__":
    main()
