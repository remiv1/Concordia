"""Module de sécurité de base pour la gestion des jetons bearer.

Ce module fournit des fonctions pour vérifier la validité des jetons bearer
dans les requêtes HTTP entrantes.

.. functions::
    - `verify_bearer_token`: Vérifie le jeton bearer standard d'une requête.
    - `verify_conf_bearer_token`: Vérifie le jeton bearer de configuration.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import os
import secrets

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from conf import BEARER_TOKEN_CONF_ENV_VAR, BEARER_TOKEN_ENV_VAR

bearer_scheme = HTTPBearer(auto_error=False)

def _verify_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
    env_var: str,
) -> None:
    """Vérifie le jeton bearer de la requête contre la variable d'environnement donnée.

    :param request: La requête HTTP lancée à l'API.
    :type request: fastapi.Request
    :param credentials: Les informations d'autorisation HTTP extraites de la requête.
    :type credentials: HTTPAuthorizationCredentials | None
    :param env_var: Variable d'environnement contenant le jeton attendu.
    :type env_var: str

    :raises HTTPException: Si le jeton bearer est invalide ou manquant.
    """
    if request.url.path == "/health":
        return

    expected_token = os.getenv(env_var, None)
    if not expected_token:
        raise HTTPException(status_code=503, detail="Le jeton d'API n'est pas configuré")
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not secrets.compare_digest(credentials.credentials, expected_token)
    ):
        raise HTTPException(
            status_code=401,
            detail="Jeton bearer invalide ou manquant",
            headers={"WWW-Authenticate": "Bearer"},
        )


def verify_bearer_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    """Dépendance FastAPI vérifiant le jeton standard (``CONCORDIA_BEARER_TOKEN``)."""
    _verify_token(request, credentials, BEARER_TOKEN_ENV_VAR)


def verify_conf_bearer_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    """Dépendance FastAPI vérifiant le jeton de configuration (``CONCORDIA_CONF_BEARER_TOKEN``)."""
    _verify_token(request, credentials, BEARER_TOKEN_CONF_ENV_VAR)
