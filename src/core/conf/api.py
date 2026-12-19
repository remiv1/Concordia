"""Module de configuration pour l'API.

Ce module fournit des constantes et des fonctions pour gérer la configuration
de l'API, notamment les variables d'environnement requises.

.. functions::
    - `get_min_len_token`: Lit et convertit la longueur minimale du jeton.
    - `build_health_response`: Construit la réponse de santé du service.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import os
from typing import Annotated

from fastapi import Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from exc import APIException

from .database import get_session

BEARER_TOKEN_ENV_VAR = "CONCORDIA_BEARER_TOKEN"
BEARER_TOKEN_CONF_ENV_VAR = "CONCORDIA_CONF_BEARER_TOKEN"
BEARER_TOKEN = os.getenv(BEARER_TOKEN_ENV_VAR, "")
BEARER_TOKEN_CONF = os.getenv(BEARER_TOKEN_CONF_ENV_VAR, "")
REQUIRED_ENVIRONMENT_VARIABLES = (BEARER_TOKEN_ENV_VAR, BEARER_TOKEN_CONF_ENV_VAR)

SessionDep = Annotated[Session, Depends(get_session)]

def get_min_len_token() -> int:
    """Récupère la longueur minimale du jeton à partir de la variable d'environnement.

    :returns: La longueur minimale du jeton
    :rtype: int
    :raises APIException: Si la variable d'environnement n'est pas un entier
    """
    required_length = os.getenv("CONCORDIA_MIN_LEN_TOKEN", "12")
    try:
        return int(required_length)
    except ValueError as e:
        raise APIException("La longueur minimale du jeton doit être un entier valide") from e

MIN_LEN_TOKEN = get_min_len_token()

def build_health_response(api: str, special_token: bool = False) -> JSONResponse:
    """Récupère le statut de la configuration de l'API.

    :param api: Nom de l'API, utilisé comme clé du statut
    :type api: str
    :param special_token: Vérifie le jeton de configuration au lieu du jeton standard
    :type special_token: bool
    :returns: La réponse JSON contenant le statut
    :rtype: JSONResponse
    """
    if special_token:
        detail = "Special token"
        token_len_ok = len(BEARER_TOKEN_CONF) >= MIN_LEN_TOKEN
    else:
        detail = "Token"
        token_len_ok = len(BEARER_TOKEN) >= MIN_LEN_TOKEN

    if not token_len_ok:
        return JSONResponse(
            content={f"status {api}": "error", "detail": f"{detail} not correctly configured"},
            status_code=503,
        )
    return JSONResponse(
        content={f"status {api}": "ok", "detail": f"{detail} correctly configured"},
        status_code=200,
    )
