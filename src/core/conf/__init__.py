"""Module de configuration pour le package core.conf.

Ce module initialise le package de configuration et peut contenir des
paramètres globaux ou des importations nécessaires pour les sous-modules.

.. module_author:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from .api import (
    get_min_len_token,
    build_health_response,
    BEARER_TOKEN_ENV_VAR,
    BEARER_TOKEN_CONF_ENV_VAR,
    REQUIRED_ENVIRONMENT_VARIABLES,
    MIN_LEN_TOKEN,
)

__all__ = [
    "get_min_len_token",
    "build_health_response",
    "BEARER_TOKEN_ENV_VAR",
    "BEARER_TOKEN_CONF_ENV_VAR",
    "REQUIRED_ENVIRONMENT_VARIABLES",
    "MIN_LEN_TOKEN",
]
