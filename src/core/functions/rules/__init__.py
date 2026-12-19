"""Module des règles de comparaison et table de correspondance des opérations.

.. class::
    - `GeneralRules`: Règles de comparaison générales.
    - `BoolealRules`: Règles de comparaison booléennes.
    - `DatalRules`: Règles de comparaison de dates.
    - `StringalRules`: Règles de comparaison de chaînes.
    - `NumericalRules`: Règles de comparaison numériques.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from .general import General as GeneralRules
from .booleal import Booleal as BoolealRules
from .datal import Datal as DatalRules
from .stringal import Stringal as StringalRules
from .numerical import Numerical as NumericalRules

MAPPER = {
    "equal": GeneralRules.equal,
    "not_equal": GeneralRules.not_equal,
    "contains": GeneralRules.contains,
    "starts_with": StringalRules.starts_with,
    "ends_with": StringalRules.ends_with,
    "string_similarity": StringalRules.string_similarity,
    "regex_match": StringalRules.regex_match,
    "numeric_less": NumericalRules.less_than,
    "numeric_greater": NumericalRules.greater_than,
    "numeric_tolerance": NumericalRules.tolerance,
    "date_tolerance": DatalRules.tolerance,
    "date_before": DatalRules.date_before,
    "date_after": DatalRules.date_after,
    "and": BoolealRules.and_,
    "or": BoolealRules.or_,
    "xor": BoolealRules.xor_,
}

__all__ = [
    "GeneralRules",
    "BoolealRules",
    "DatalRules",
    "StringalRules",
    "NumericalRules",
    "MAPPER",
]
