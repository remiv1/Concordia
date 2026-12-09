"""Module de transformation pour les données numériques"""
from __future__ import annotations

from decimal import Decimal
from builtins import abs
from typing import Generic, TypeVar, overload

T = TypeVar("T", bound=float | int | Decimal)


class Numerical(Generic[T]):
    """Classe d'objet pour la transformation des données numériques."""

    def __init__(self, value: T) -> None:
        self.value = value

    def abs(self) -> T:
        """Retourne la valeur absolue du nombre donné."""
        t = type(self.value)
        return t(abs(self.value))

    def negate(self) -> T:
        """Retourne l'opposé du nombre donné."""
        t = type(self.value)
        return t(-self.value)

    def clamp(self, min_value: T, max_value: T) -> T:
        """Retourne la valeur limitée entre min_value et max_value."""
        t = type(self.value)
        return t(max(min_value, min(self.value, max_value)))

    @overload
    def add(self, *, increment: int) -> int:...
    @overload
    def add(self, *, increment: float) -> float:...
    @overload
    def add(self, *, increment: Decimal) -> Decimal:...
    def add(self, *, increment: int|float|Decimal) -> int|float|Decimal:
        """Retourne la valeur augmentée de l'incrément donné."""
        if isinstance(self.value, int) and isinstance(increment, int):
            return self.value + increment
        if isinstance(self.value, float) and isinstance(increment, float):
            return self.value + increment
        if isinstance(self.value, Decimal) and isinstance(increment, Decimal):
            return self.value + increment
        raise TypeError("Incompatible types for add operation")

    @overload
    def subtract(self, *, decrement: int) -> int:...
    @overload
    def subtract(self, *, decrement: float) -> float:...
    @overload
    def subtract(self, *, decrement: Decimal) -> Decimal:...
    def subtract(self, *, decrement: int|float|Decimal) -> int|float|Decimal:
        """Retourne la valeur diminuée du décrément donné."""
        if isinstance(self.value, int) and isinstance(decrement, int):
            return self.value - decrement
        if isinstance(self.value, float) and isinstance(decrement, float):
            return self.value - decrement
        if isinstance(self.value, Decimal) and isinstance(decrement, Decimal):
            return self.value - decrement
        raise TypeError("Incompatible types for subtract operation")

    @overload
    def multiply(self, *, factor: int) -> int:...
    @overload
    def multiply(self, *, factor: float) -> float:...
    @overload
    def multiply(self, *, factor: Decimal) -> Decimal:...
    def multiply(self, *, factor: int|float|Decimal) -> int|float|Decimal:
        """Retourne la valeur multipliée par le facteur donné."""
        if isinstance(self.value, int) and isinstance(factor, int):
            return self.value * factor
        if isinstance(self.value, float) and isinstance(factor, float):
            return self.value * factor
        if isinstance(self.value, Decimal) and isinstance(factor, Decimal):
            return self.value * factor
        raise TypeError("Incompatible types for multiply operation")

    @overload
    def divide(self, *,divisor: int) -> int:...
    @overload
    def divide(self, *,divisor: float) -> float:...
    @overload
    def divide(self, *,divisor: Decimal) -> Decimal:...
    def divide(self, *,divisor: int|float|Decimal) -> int|float|Decimal:
        """Retourne la valeur divisée par le diviseur donné."""
        if isinstance(self.value, int) and isinstance(divisor, int):
            return self.value // divisor
        if isinstance(self.value, float) and isinstance(divisor, float):
            return self.value / divisor
        if isinstance(self.value, Decimal) and isinstance(divisor, Decimal):
            return self.value / divisor
        raise TypeError("Incompatible types for divide operation")
