"""Module de transformation des booléens."""
from __future__ import annotations

class Booleal:
    """Classe de transformation des booléens."""

    def not_(self, value: int | str | bool) -> bool:
        """Renvoie la valeur opposée du booléen."""
        try:
            if isinstance(value, str):
                value = value.lower() in ("true", "1", "yes")
            else:
                value = bool(value)
        except ValueError as e:
            raise ValueError(f"Impossible de convertir la valeur en booléen : {value}") from e
        return not value

    def and_(self, value: int | str | bool, other: int | str | bool) -> bool:
        """Renvoie le résultat de l'opération ET avec un autre booléen."""
        try:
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
                f"Impossible de convertir la valeur en booléen : {value}, {other}"
            ) from e

        return value and other

    def or_(self, value: int | str | bool, other: int | str | bool) -> bool:
        """Renvoie le résultat de l'opération OU avec un autre booléen."""
        try:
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
                f"Impossible de convertir la valeur en booléen : {value}, {other}"
            ) from e

        return value or other

    def xor_(self, value: int | str | bool, other: int | str | bool) -> bool:
        """Renvoie le résultat de l'opération OU exclusif avec un autre booléen."""
        try:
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
                f"Impossible de convertir la valeur en booléen : {value}, {other}"
            ) from e

        return value != other
