"""Module pour les exceptions liées aux données."""

class NonFlatDataError(ValueError):
    """Exception levée lorsque les données ne sont pas plates."""

class NotSupportedFormatError(ValueError):
    """Exception levée lorsque le format de fichier n'est pas supporté."""

class BadHeaderError(ValueError):
    """Exception levée lorsque les en-têtes des colonnes ne sont pas valides."""

class WithoutActiveSheetError(ValueError):
    """Exception levée lorsque le fichier Excel ne contient pas de feuille active."""
