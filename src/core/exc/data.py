"""Module pour les exceptions liées aux données.

.. errorclass::
    - `NonFlatDataError`: Les données d'entrée ne sont pas plates.
    - `NotSupportedFormatError`: Le format du fichier n'est pas pris en charge.
    - `BadHeaderError`: Les en-têtes de colonnes ne sont pas valides.
    - `WithoutActiveSheetError`: Le classeur ne contient pas de feuille active.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""

class NonFlatDataError(ValueError):
    """Exception levée lorsque les données ne sont pas plates."""

class NotSupportedFormatError(ValueError):
    """Exception levée lorsque le format de fichier n'est pas supporté."""

class BadHeaderError(ValueError):
    """Exception levée lorsque les en-têtes des colonnes ne sont pas valides."""

class WithoutActiveSheetError(ValueError):
    """Exception levée lorsque le fichier Excel ne contient pas de feuille active."""
