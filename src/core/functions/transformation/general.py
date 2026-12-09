"""Module de transformation générale."""
from __future__ import annotations

import ast
import operator
from datetime import datetime, date
from decimal import (
    Decimal,
    InvalidOperation,
    ROUND_CEILING,
    ROUND_DOWN,
    ROUND_FLOOR,
)
from typing import Any, Callable, Generic, TypeVar, overload
from enum import Enum

T = TypeVar("T", str, int, float, Decimal, bool, date, datetime)

class RoundingType(Enum):
    """Types d'arrondi disponibles."""

    TRUNCATE = "truncate"
    CEILING = "ceiling"
    FLOOR = "floor"


class General(Generic[T]):
    """Classe de transformation générale."""

    def __init__(self, value: T | None) -> None:
        self.value = value
        self._comparators_map: dict[
            type[ast.cmpop], Callable[[Any, Any], Any]
        ] = {
            ast.Eq: operator.eq,
            ast.NotEq: operator.ne,
            ast.Lt: operator.lt,
            ast.LtE: operator.le,
            ast.Gt: operator.gt,
            ast.GtE: operator.ge,
            ast.In: lambda a, b: a in b,
            ast.NotIn: lambda a, b: a not in b,
            ast.Is: operator.is_,
            ast.IsNot: operator.is_not,
        }

    def _evaluate_test(self, expression: str) -> bool:
        tree = ast.parse(expression, mode="eval")
        node = tree.body

        if not isinstance(node, ast.Compare):
            raise ValueError("Le test doit être une comparaison.")

        left = self._resolve(node.left, self.value)

        for op_node, comparator in zip(node.ops, node.comparators):
            right = self._resolve(comparator, self.value)
            operation = self._comparators_map.get(type(op_node))
            if operation is None:
                raise ValueError(
                    f"Opérateur non autorisé: {type(op_node).__name__}"
                )
            if not operation(left, right):
                return False
            left = right
        return True

    def _resolve(self, node: ast.AST, value: Any) -> Any:
        if isinstance(node, ast.Name) and node.id == "value":
            return value

        try:
            return ast.literal_eval(node)
        except (ValueError, TypeError) as exc:
            raise ValueError("Expression non autorisée") from exc

    def default(self, default: T) -> T:
        """Retourne la valeur par défaut si elle est None."""
        return self.value if self.value is not None else default

    def null_if(self, test: str) -> T | None:
        """Retourne None si la valeur correspond au test."""
        is_ok = self._evaluate_test(f"value {test}")
        return None if is_ok else self.value


    @overload
    def cast(
        self,
        target_type: type[str],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: None = None,
    ) -> str:...
    @overload
    def cast(
        self,
        target_type: type[bool],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: None = None,
    ) -> bool:...
    @overload
    def cast(
        self,
        target_type: type[int],
        precision: int | None = None,
        scale: None = None,
        rounding: RoundingType | None = None,
        format_: None = None,
    ) -> int:...
    @overload
    def cast(
        self,
        target_type: type[float],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: None = None,
    ) -> float:...
    @overload
    def cast(
        self,
        target_type: type[Decimal],
        precision: int,
        scale: int,
        rounding: RoundingType | None = None,
        format_: None = None,
    ) -> Decimal:...
    @overload
    def cast(
        self,
        target_type: type[datetime],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: str = "%Y-%m-%dT%H:%M:%S",
    ) -> datetime:...
    @overload
    def cast(
        self,
        target_type: type[date],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: str = "%Y-%m-%d",
    ) -> date:...
    def cast(
        self,
        target_type: type[Any],
        precision: int | None = None,
        scale: int | None = None,
        rounding: RoundingType | None = None,
        format_: str | None = None,
    ) -> Any:
        """Convertit la valeur en appliquant les paramètres du type cible."""
        if self.value is None:
            raise ValueError("Impossible de caster une valeur None")

        return self._cast_value(
            self.value,
            target_type,
            rounding,
            precision,
            scale,
            format_,
        )

    def _cast_value( # pylint: disable=R0913,R0917
        self,
        value: T,
        target_type: type[Any],
        rounding: RoundingType | None,
        precision: int | None,
        scale: int | None,
        format_: str | None,
    ) -> Any:
        supported_types = (str, bool, int, float, Decimal, date, datetime)
        if target_type not in supported_types:
            raise TypeError(f"Type cible non pris en charge : {target_type}")

        if target_type is int:
            if precision is not None or scale is not None or format_ is not None:
                raise ValueError("Paramètres incompatibles avec une conversion en int")
            return self._cast_integer(value, rounding)

        if target_type is Decimal:
            if format_ is not None:
                raise ValueError("format_ est incompatible avec une conversion en Decimal")
            return self._cast_decimal(value, precision, scale, rounding)

        if target_type in (date, datetime):
            if rounding is not None or precision is not None or scale is not None:
                raise ValueError(
                    "Paramètres numériques incompatibles avec une conversion de date"
                )
            return self._cast_date(value, target_type, format_)

        if (
            rounding is not None
            or precision is not None
            or scale is not None
            or format_ is not None
        ):
            raise ValueError("Paramètres incompatibles avec le type cible")

        return self._cast_simple(value, target_type)

    @staticmethod
    def _cast_simple(value: T, target_type: type[Any]) -> Any:
        try:
            if target_type is str:
                return str(value)
            if target_type is bool:
                return bool(value)
            if target_type is float:
                if isinstance(value, (date, datetime)):
                    raise TypeError("Une date ne peut pas être convertie en float")
                return float(value)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"Impossible de caster la valeur en {target_type}") from exc

        raise TypeError(f"Type cible non pris en charge : {target_type}")

    @staticmethod
    def _rounding_mode(rounding: RoundingType | None) -> str:
        rounding_modes = {
            RoundingType.TRUNCATE: ROUND_DOWN,
            RoundingType.CEILING: ROUND_CEILING,
            RoundingType.FLOOR: ROUND_FLOOR,
        }
        try:
            return rounding_modes[
                rounding if rounding is not None else RoundingType.TRUNCATE
            ]
        except (KeyError, TypeError) as exc:
            raise ValueError("Mode d'arrondi non pris en charge") from exc

    def _cast_integer(self, value: T, rounding: RoundingType | None) -> int:
        try:
            numeric_value = (
                Decimal(int(value))
                if isinstance(value, bool)
                else Decimal(str(value))
            )
            return int(
                numeric_value.to_integral_value(
                    rounding=self._rounding_mode(rounding)
                )
            )
        except (InvalidOperation, TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Impossible de caster la valeur en int") from exc

    def _cast_decimal(
        self,
        value: T,
        precision: int | None,
        scale: int | None,
        rounding: RoundingType | None,
    ) -> Decimal:
        if precision is None or scale is None:
            raise ValueError("precision et scale sont requis pour Decimal")
        if precision <= 0:
            raise ValueError("precision doit être strictement positive")
        if scale < 0 or scale > precision:
            raise ValueError("scale doit être compris entre 0 et precision")

        try:
            converted = Decimal(str(value)).quantize(
                Decimal(1).scaleb(-scale),
                rounding=self._rounding_mode(rounding),
            )
        except (InvalidOperation, TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Impossible de caster la valeur en Decimal") from exc

        if converted and converted.adjusted() >= precision - scale:
            raise ValueError("La valeur dépasse la précision demandée")
        return converted

    @staticmethod
    def _cast_date(
        value: T,
        target_type: type[date] | type[datetime],
        format_: str | None,
    ) -> date | datetime:
        if format_ is None:
            raise ValueError("format_ est requis pour une conversion de date")
        if not isinstance(value, str):
            raise ValueError("La valeur à convertir doit être une chaîne")
        try:
            converted_datetime = datetime.strptime(value, format_)
        except ValueError as exc:
            raise ValueError(
                f"Impossible de caster la valeur en {target_type}"
            ) from exc
        return (
            converted_datetime
            if target_type is datetime
            else converted_datetime.date()
        )
