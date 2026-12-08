"""Module de transformation pour les données numériques"""
from __future__ import annotations

from typing import Iterable, TypeVar, overload
from decimal import Decimal
from builtins import abs

T = TypeVar("T", bound=float | int | Decimal)

class Numerical:
    """Classe d'objet pour la transformation des données numériques."""
    def __init__(self, collection: Iterable[T]):
        self.collection = list(collection)

    def abs(self, value: T) -> T:
        """Retourne la valeur absolue du nombre donné."""
        t = type(value)
        return t(abs(value))

    def negate(self, value: T) -> T:
        """Retourne l'opposé du nombre donné."""
        t = type(value)
        return t(-value)

    def clamp(self, value: T, min_value: T, max_value: T) -> T:
        """Retourne la valeur limitée entre min_value et max_value."""
        t = type(value)
        return t(max(min_value, min(value, max_value)))

    @overload
    def add(self, value: int, increment: int) -> int:...
    @overload
    def add(self, value: float, increment: float) -> float:...
    @overload
    def add(self, value: Decimal, increment: Decimal) -> Decimal:...
    def add(self, value: int|float|Decimal, increment: int|float|Decimal) -> int|float|Decimal:
        """Retourne la valeur augmentée de l'incrément donné."""
        if isinstance(value, int) and isinstance(increment, int):
            return value + increment
        if isinstance(value, float) and isinstance(increment, float):
            return value + increment
        if isinstance(value, Decimal) and isinstance(increment, Decimal):
            return value + increment
        raise TypeError("Incompatible types for add operation")

    @overload
    def subtract(self, value: int, decrement: int) -> int:...
    @overload
    def subtract(self, value: float, decrement: float) -> float:...
    @overload
    def subtract(self, value: Decimal, decrement: Decimal) -> Decimal:...
    def subtract(self, value: int|float|Decimal, decrement: int|float|Decimal) -> int|float|Decimal:
        """Retourne la valeur diminuée du décrément donné."""
        if isinstance(value, int) and isinstance(decrement, int):
            return value - decrement
        if isinstance(value, float) and isinstance(decrement, float):
            return value - decrement
        if isinstance(value, Decimal) and isinstance(decrement, Decimal):
            return value - decrement
        raise TypeError("Incompatible types for subtract operation")

    @overload
    def multiply(self, value: int, factor: int) -> int:...
    @overload
    def multiply(self, value: float, factor: float) -> float:...
    @overload
    def multiply(self, value: Decimal, factor: Decimal) -> Decimal:...
    def multiply(self, value: int|float|Decimal, factor: int|float|Decimal) -> int|float|Decimal:
        """Retourne la valeur multipliée par le facteur donné."""
        if isinstance(value, int) and isinstance(factor, int):
            return value * factor
        if isinstance(value, float) and isinstance(factor, float):
            return value * factor
        if isinstance(value, Decimal) and isinstance(factor, Decimal):
            return value * factor
        raise TypeError("Incompatible types for multiply operation")

    @overload
    def divide(self, value: int, divisor: int) -> int:...
    @overload
    def divide(self, value: float, divisor: float) -> float:...
    @overload
    def divide(self, value: Decimal, divisor: Decimal) -> Decimal:...
    def divide(self, value: int|float|Decimal, divisor: int|float|Decimal) -> int|float|Decimal:
        """Retourne la valeur divisée par le diviseur donné."""
        if isinstance(value, int) and isinstance(divisor, int):
            return value // divisor
        if isinstance(value, float) and isinstance(divisor, float):
            return value / divisor
        if isinstance(value, Decimal) and isinstance(divisor, Decimal):
            return value / divisor
        raise TypeError("Incompatible types for divide operation")
