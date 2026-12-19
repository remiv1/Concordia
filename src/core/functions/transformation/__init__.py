"""Module de transformation des données.

.. class::
    - `GeneralTransfo`: Transformations générales et conversions de type.
    - `BoolealTransfo`: Transformations booléennes.
    - `DatalTransfo`: Transformations de dates.
    - `NumericalTransfo`: Transformations numériques.
    - `StringalTransfo`: Transformations de chaînes de caractères.

.. functions::
    - `get_class_and_method`: Résout la classe et la méthode d'une opération.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from typing import cast

from .general import General as GeneralTransfo
from .booleal import Booleal as BoolealTransfo
from .datal import Datal as DatalTransfo
from .numerical import Numerical as NumericalTransfo
from .stringal import Stringal as StringalTransfo

MAPPER: dict[str, dict[str, object]] = {
    "default": {"class": GeneralTransfo, "method": "default"},
    "null_if": {"class": GeneralTransfo, "method": "null_if"},
    "cast": {"class": GeneralTransfo, "method": "cast"},
    "not": {"class": BoolealTransfo, "method": "not_"},
    "and": {"class": BoolealTransfo, "method": "and_"},
    "or": {"class": BoolealTransfo, "method": "or_"},
    "xor": {"class": BoolealTransfo, "method": "xor_"},
    "formater": {"class": DatalTransfo, "method": "formater"},
    "date_add": {"class": DatalTransfo, "method": "add"},
    "start_of_month": {"class": DatalTransfo, "method": "start_of_month"},
    "end_of_month": {"class": DatalTransfo, "method": "end_of_month"},
    "abs": {"class": NumericalTransfo, "method": "abs"},
    "negate": {"class": NumericalTransfo, "method": "negate"},
    "clamp": {"class": NumericalTransfo, "method": "clamp"},
    "add": {"class": NumericalTransfo, "method": "add"},
    "subtract": {"class": NumericalTransfo, "method": "subtract"},
    "multiply": {"class": NumericalTransfo, "method": "multiply"},
    "divide": {"class": NumericalTransfo, "method": "divide"},
    "strip": {"class": StringalTransfo, "method": "strip"},
    "lstrip": {"class": StringalTransfo, "method": "lstrip"},
    "rstrip": {"class": StringalTransfo, "method": "rstrip"},
    "lower": {"class": StringalTransfo, "method": "lower"},
    "upper": {"class": StringalTransfo, "method": "upper"},
    "capitalize": {"class": StringalTransfo, "method": "capitalize"},
    "casefold": {"class": StringalTransfo, "method": "casefold"},
    "replace": {"class": StringalTransfo, "method": "replace"},
    "regex_replace": {"class": StringalTransfo, "method": "regex_replace"},
    "remove_prefix": {"class": StringalTransfo, "method": "remove_prefix"},
    "remove_suffix": {"class": StringalTransfo, "method": "remove_suffix"},
    "substring": {"class": StringalTransfo, "method": "substring"},
    "normalize_whitespace": {"class": StringalTransfo, "method": "normalize_whitespace"},
    "remove_accents": {"class": StringalTransfo, "method": "remove_accents"},
    "alphanumeric_only": {"class": StringalTransfo, "method": "alphanumeric_only"},
}

def get_class_and_method(method_name: str) -> tuple[object, str]:
    """Retourne la classe et la méthode correspondant à l'opération donnée."""
    transformation = MAPPER[method_name]
    return transformation["class"], cast(str, transformation["method"])

__all__ = [
    "GeneralTransfo",
    "BoolealTransfo",
    "DatalTransfo",
    "NumericalTransfo",
    "StringalTransfo",
    "MAPPER",
    "get_class_and_method",
]
