"""Module d'exceptions pour l'API.

Ce module fournit des classes d'exceptions personnalisées pour gérer les erreurs spécifiques à
l'API.

.. errorclass::
    - `APIException`: Classe de base des exceptions de l'API.
    - `APINotFoundException`: La ressource demandée n'existe pas.
    - `APIUnauthorizedException`: L'accès à la ressource n'est pas authentifié.
    - `APIForbiddenException`: L'accès à la ressource est interdit.
    - `APIBadRequestException`: La requête reçue est invalide.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""

class APIException(Exception):
    """Classe de base pour les exceptions spécifiques à l'API."""

    def __init__(self, message: str):
        """Initialise l'exception avec le message destiné à l'appelant.

        :param message: Description de l'erreur rencontrée.
        :type message: str
        """
        super().__init__(message)

class APINotFoundException(APIException):
    """Exception levée lorsque la ressource demandée n'est pas trouvée."""

    def __init__(self, message: str = "Ressource non trouvée"):
        """Initialise l'exception de ressource introuvable.

        :param message: Description de la ressource absente.
        :type message: str
        """
        super().__init__(message)

class APIUnauthorizedException(APIException):
    """Exception levée lorsque l'accès à la ressource est non autorisé."""

    def __init__(self, message: str = "Accès non autorisé"):
        """Initialise l'exception d'accès non autorisé.

        :param message: Description du refus d'authentification.
        :type message: str
        """
        super().__init__(message)

class APIForbiddenException(APIException):
    """Exception levée lorsque l'accès à la ressource est interdit."""

    def __init__(self, message: str = "Accès interdit"):
        """Initialise l'exception d'accès interdit.

        :param message: Description de l'autorisation refusée.
        :type message: str
        """
        super().__init__(message)

class APIBadRequestException(APIException):
    """Exception levée lorsque la requête est invalide."""

    def __init__(self, message: str = "Requête invalide"):
        """Initialise l'exception de requête invalide.

        :param message: Description de l'erreur de requête.
        :type message: str
        """
        super().__init__(message)
