"""Module pour les règles numériques.

.. class::
    - `Numerical`: Compare des valeurs numériques.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from typing import Literal, overload
from decimal import Decimal

Numeric = int | float | Decimal

class Numerical:
    """Classe pour les règles numériques.

    .. methods::
        - `less_than`: Compare les valeurs selon l'ordre croissant.
        - `greater_than`: Compare les valeurs selon l'ordre décroissant.
        - `tolerance`: Vérifie une tolérance numérique absolue ou relative.
    """
    @overload
    def __init__(self, left: int, right: int) -> None: ...
    @overload
    def __init__(self, left: float, right: float) -> None: ...
    @overload
    def __init__(self, left: Decimal, right: Decimal) -> None: ...
    def __init__(self, left: Numeric, right: Numeric) -> None:
        """Initialise la règle avec deux valeurs numériques de même type.

        :param left: Valeur numérique du côté gauche.
        :type left: Numeric
        :param right: Valeur numérique du côté droit.
        :type right: Numeric
        """
        self.left = left
        self.right = right

    def less_than(self, *, equal_allowed: bool = False) -> bool:
        """Vérifie si la valeur de gauche est inférieure à la valeur de droite (ou égale)."""
        if equal_allowed:
            return self.left <= self.right
        return self.left < self.right

    def greater_than(self, *, equal_allowed: bool = False) -> bool:
        """Vérifie si la valeur de gauche est supérieure à la valeur de droite (ou égale)."""
        if equal_allowed:
            return self.left >= self.right
        return self.left > self.right

    def tolerance(self, *, type_: Literal["RELATIVE", "ABSOLUTE"], value: Numeric) -> bool:
        """Vérifie si la différence entre les valeurs est dans la tolérance spécifiée."""
        if type(self.right) != type(self.left):
            raise TypeError("Les types de gauche et de droite doivent être identiques.")

        if isinstance(self.left, Decimal) and isinstance(self.right, Decimal):
            difference = abs(self.left - self.right)
        elif isinstance(self.left, float) and isinstance(self.right, float):
            difference = abs(self.left - self.right)
        elif isinstance(self.left, int) and isinstance(self.right, int):
            difference = abs(self.left - self.right)
        else:
            raise TypeError("Les types numériques ne sont pas pris en charge.")

        if type_ == "RELATIVE":
            if self.right == 0:
                raise ValueError("Division par zéro dans la tolérance relative.")
            return float(difference) / float(abs(self.right)) <= value
        return difference <= value
