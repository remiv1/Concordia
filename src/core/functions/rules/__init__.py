"""Module pour les règles booléennes."""
from __future__ import annotations

from .general import General as GeneralRules
from .booleal import Booleal as BoolealRules
from .datal import Datal as DatalRules
from .stringal import Stringal as StringalRules

__all__ = [
    "GeneralRules",
    "BoolealRules",
    "DatalRules",
    "StringalRules",
]
