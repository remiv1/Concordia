"""Module d'exceptions pour l'API.

Ce module fournit des classes d'exceptions personnalisées pour gérer les erreurs spécifiques à
l'API.

.. module_author:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""

class APIException(Exception):
    """Classe de base pour les exceptions spécifiques à l'API."""

    def __init__(self, message: str):
        super().__init__(message)

class APINotFoundException(APIException):
    """Exception levée lorsque la ressource demandée n'est pas trouvée."""

    def __init__(self, message: str = "Ressource non trouvée"):
        super().__init__(message)

class APIUnauthorizedException(APIException):
    """Exception levée lorsque l'accès à la ressource est non autorisé."""

    def __init__(self, message: str = "Accès non autorisé"):
        super().__init__(message)

class APIForbiddenException(APIException):
    """Exception levée lorsque l'accès à la ressource est interdit."""

    def __init__(self, message: str = "Accès interdit"):
        super().__init__(message)

class APIBadRequestException(APIException):
    """Exception levée lorsque la requête est invalide."""

    def __init__(self, message: str = "Requête invalide"):
        super().__init__(message)
