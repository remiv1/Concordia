"""Fonctions générales pour les règles de données.

.. class::
    - `General`: Compare des valeurs générales de types compatibles.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from decimal import Decimal
from typing import overload

Numerical = int | float | Decimal

class General:
    """Classe contenant des fonctions générales pour les règles de données.

    .. methods::
        - `equal`: Vérifie l'égalité des valeurs.
        - `not_equal`: Vérifie la différence entre les valeurs.
        - `contains`: Vérifie si une valeur contient ou couvre l'autre.
    """

    @overload
    def __init__(self, right: str, left: str) -> None: ...
    @overload
    def __init__(self, right: bool, left: bool) -> None: ...
    @overload
    def __init__(self, right: Numerical, left: Numerical) -> None: ...
    def __init__(self, right: str | Numerical | bool, left: str | Numerical | bool):
        """Initialise la règle générale avec deux valeurs comparables.

        :param right: Valeur du côté droit.
        :type right: str | Numerical | bool
        :param left: Valeur du côté gauche.
        :type left: str | Numerical | bool
        """
        self.right = right
        self.left = left

    def equal(self) -> bool:
        """Vérifie si les valeurs de droite et de gauche sont égales."""
        return self.right == self.left

    def not_equal(self) -> bool:
        """Vérifie si les valeurs de droite et de gauche sont différentes."""
        return self.right != self.left

    def contains(self) -> bool:
        """Vérifie si la valeur de gauche contient la valeur de droite."""
        if isinstance(self.left, bool) or isinstance(self.right, bool):
            return False

        if isinstance(self.left, str) and isinstance(self.right, str):
            return self.right in self.left

        if (
            isinstance(self.left, (int, float, Decimal))
            and isinstance(self.right, (int, float, Decimal))
        ):
            return abs(self.left) >= abs(self.right)

        return False
