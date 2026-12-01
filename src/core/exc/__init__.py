"""Module d'exceptions pour le core.

Ce module fournit des classes d'exceptions personnalisées pour gérer les erreurs spécifiques
au core.

.. module_author:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from .api import (
    APIException,
    APINotFoundException,
    APIUnauthorizedException,
    APIForbiddenException,
    APIBadRequestException,
)

__all__ = [
    "APIException",
    "APINotFoundException",
    "APIUnauthorizedException",
    "APIForbiddenException",
    "APIBadRequestException",
]
