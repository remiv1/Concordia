"""Module d'exceptions pour le core.

Ce module fournit des classes d'exceptions personnalisées pour gérer les erreurs spécifiques
au core.

.. errorclass::
    - `APIException`: Classe de base des exceptions de l'API.
    - `APINotFoundException`: La ressource demandée n'existe pas.
    - `APIUnauthorizedException`: L'accès à la ressource n'est pas authentifié.
    - `APIForbiddenException`: L'accès à la ressource est interdit.
    - `APIBadRequestException`: La requête reçue est invalide.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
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
