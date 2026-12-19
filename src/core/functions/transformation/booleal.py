"""Module de transformation des booléens.

.. class::
    - `Booleal`: Applique des opérations logiques à des valeurs booléennes.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

class Booleal:
    """Classe de transformation des booléens.

    .. methods::
        - `not_`: Inverse la valeur booléenne.
        - `and_`: Applique une conjonction logique.
        - `or_`: Applique une disjonction logique.
        - `xor_`: Applique un OU exclusif logique.
    """

    def __init__(self, value: int | str | bool) -> None:
        """Initialise la transformation après validation de la valeur booléenne.

        :param value: Valeur booléenne ou représentation textuelle à convertir.
        :type value: int | str | bool

        :raises ValueError: Si la valeur ne représente pas un booléen accepté.
        """
        if isinstance(value, str):
            if value.lower() not in ("true", "1", "yes", "false", "0", "no"):
                raise ValueError(f"Valeur booléenne non valide : {value}")
        elif value not in (0, 1):
            raise ValueError(f"Valeur booléenne non valide : {value}")
        self.value = value

    def not_(self) -> bool:
        """Renvoie la valeur opposée du booléen."""
        try:
            value = self.value
            if isinstance(value, str):
                value = value.lower() in ("true", "1", "yes")
            else:
                value = bool(value)
        except ValueError as e:
            raise ValueError(f"Impossible de convertir la valeur en booléen : {self.value}") from e
        return not value

    def and_(self, other: int | str | bool) -> bool:
        """Renvoie le résultat de l'opération ET avec un autre booléen."""
        try:
            value = self.value
            if isinstance(value, str):
                value = value.lower() in ("true", "1", "yes")
            else:
                value = bool(value)
            if isinstance(other, str):
                other = other.lower() in ("true", "1", "yes")
            else:
                other = bool(other)
        except ValueError as e:
            raise ValueError(
                f"Impossible de convertir la valeur en booléen : {self.value}, {other}"
            ) from e

        return value and other

    def or_(self, other: int | str | bool) -> bool:
        """Renvoie le résultat de l'opération OU avec un autre booléen."""
        try:
            if isinstance(self.value, str):
                value = self.value.lower() in ("true", "1", "yes")
            else:
                value = bool(self.value)
            if isinstance(other, str):
                other = other.lower() in ("true", "1", "yes")
            else:
                other = bool(other)
        except ValueError as e:
            raise ValueError(
                f"Impossible de convertir la valeur en booléen : {self.value}, {other}"
            ) from e

        return value or other

    def xor_(self, other: int | str | bool) -> bool:
        """Renvoie le résultat de l'opération OU exclusif avec un autre booléen."""
        try:
            if isinstance(self.value, str):
                value = self.value.lower() in ("true", "1", "yes")
            else:
                value = bool(self.value)
            if isinstance(other, str):
                other = other.lower() in ("true", "1", "yes")
            else:
                other = bool(other)
        except ValueError as e:
            raise ValueError(
                f"Impossible de convertir la valeur en booléen : {self.value}, {other}"
            ) from e

        return value != other
