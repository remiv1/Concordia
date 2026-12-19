"""Module de sécurité de base pour la gestion des jetons bearer.

Ce module fournit des fonctions pour vérifier la validité des jetons bearer
dans les requêtes HTTP entrantes.

.. functions::
    - `verify_bearer_token`: Vérifie le jeton bearer standard.
    - `verify_conf_bearer_token`: Vérifie le jeton bearer de configuration.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from .main import (
    verify_bearer_token,
    verify_conf_bearer_token,
)

__all__ = [
    "verify_bearer_token",
    "verify_conf_bearer_token",
]
