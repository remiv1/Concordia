"""Module de transformation pour les données numériques.

.. class::
    - `Numerical`: Applique des transformations à des valeurs numériques.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from decimal import Decimal
from builtins import abs
from typing import Generic, TypeVar, overload

T = TypeVar("T", bound=float | int | Decimal)


class Numerical(Generic[T]):
    """Classe d'objet pour la transformation des données numériques.

    .. methods::
        - `abs`: Renvoie la valeur absolue.
        - `negate`: Renvoie l'opposé de la valeur.
        - `clamp`: Limite la valeur à un intervalle.
        - `add`: Ajoute une valeur numérique.
        - `subtract`: Soustrait une valeur numérique.
        - `multiply`: Multiplie par une valeur numérique.
        - `divide`: Divise par une valeur numérique.
    """

    def __init__(self, value: T) -> None:
        """Initialise la transformation avec la valeur numérique.

        :param value: Nombre à transformer.
        :type value: float | int | Decimal
        """
        self.value = value

    def abs(self) -> T:
        """Retourne la valeur absolue du nombre donné.

        :returns: Valeur absolue du nombre.
        :rtype: float | int | Decimal
        """
        t = type(self.value)
        return t(abs(self.value))

    def negate(self) -> T:
        """Retourne l'opposé du nombre donné.

        :returns: Opposé du nombre.
        :rtype: float | int | Decimal
        """
        t = type(self.value)
        return t(-self.value)

    def clamp(self, min_value: T, max_value: T) -> T:
        """Limite la valeur à l'intervalle défini par les bornes.

        :param min_value: Borne minimale de l'intervalle.
        :type min_value: float | int | Decimal
        :param max_value: Borne maximale de l'intervalle.
        :type max_value: float | int | Decimal

        :returns: Valeur comprise entre les bornes.
        :rtype: float | int | Decimal
        """
        t = type(self.value)
        return t(max(min_value, min(self.value, max_value)))

    @overload
    def add(self, *, increment: int) -> int:...
    @overload
    def add(self, *, increment: float) -> float:...
    @overload
    def add(self, *, increment: Decimal) -> Decimal:...
    def add(self, *, increment: int|float|Decimal) -> int|float|Decimal:
        """Ajoute un incrément de même type que la valeur courante.

        :param increment: Quantité à ajouter.
        :type increment: int | float | Decimal

        :returns: Somme de la valeur et de l'incrément.
        :rtype: int | float | Decimal

        :raises TypeError: Si les types numériques sont incompatibles.
        """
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
        """Soustrait un décrément de même type que la valeur courante.

        :param decrement: Quantité à soustraire.
        :type decrement: int | float | Decimal

        :returns: Différence entre la valeur et le décrément.
        :rtype: int | float | Decimal

        :raises TypeError: Si les types numériques sont incompatibles.
        """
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
        """Multiplie la valeur par un facteur de même type.

        :param factor: Facteur multiplicatif.
        :type factor: int | float | Decimal

        :returns: Produit de la valeur et du facteur.
        :rtype: int | float | Decimal

        :raises TypeError: Si les types numériques sont incompatibles.
        """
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
        """Divise la valeur par un diviseur de même type.

        :param divisor: Diviseur.
        :type divisor: int | float | Decimal

        :returns: Quotient, avec division entière pour les valeurs entières.
        :rtype: int | float | Decimal

        :raises TypeError: Si les types numériques sont incompatibles.
        """
        if isinstance(self.value, int) and isinstance(divisor, int):
            return self.value // divisor
        if isinstance(self.value, float) and isinstance(divisor, float):
            return self.value / divisor
        if isinstance(self.value, Decimal) and isinstance(divisor, Decimal):
            return self.value / divisor
        raise TypeError("Incompatible types for divide operation")
