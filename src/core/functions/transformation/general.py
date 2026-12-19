"""Module de transformation générale.

.. class::
    - `RoundingType`: Modes d'arrondi acceptés par les conversions numériques.
    - `General`: Transformations générales et conversions de type.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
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


CAST_TYPES: dict[str, type[Any]] = {
    "str": str, "string": str, "bool": bool, "boolean": bool,
    "int": int, "integer": int, "float": float, "decimal": Decimal,
    "date": date, "datetime": datetime,
}


class General(Generic[T]):
    """Classe de transformation générale.

    .. methods::
        - `default`: Renvoie une valeur par défaut si la valeur source est absente.
        - `null_if`: Remplace par ``None`` une valeur qui satisfait un test.
        - `cast`: Convertit la valeur selon le type et les paramètres demandés.
        - `validate_cast_parameters`: Vérifie la compatibilité des paramètres de conversion.
    """

    def __init__(self, value: T | None) -> None:
        """Initialise la transformation avec sa valeur d'entrée.

        :param value: Valeur à transformer, éventuellement absente.
        :type value: str | int | float | Decimal | bool | date | datetime | None
        """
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
        """Évalue une expression de comparaison autorisée sur la valeur courante.

        :param expression: Comparaison à analyser et à évaluer.
        :type expression: str

        :returns: Résultat de la comparaison.
        :rtype: bool

        :raises ValueError: Si l'expression n'est pas une comparaison autorisée.
        """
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
        """Résout une référence à ``value`` ou une constante littérale.

        :param node: Nœud de l'expression à résoudre.
        :type node: ast.AST
        :param value: Valeur associée à l'identifiant ``value``.
        :type value: Any
        :returns: Valeur résolue du nœud.
        :rtype: Any
        :raises ValueError: Si le nœud ne représente pas une valeur autorisée.
        """
        if isinstance(node, ast.Name) and node.id == "value":
            return value

        try:
            return ast.literal_eval(node)
        except (ValueError, TypeError) as exc:
            raise ValueError("Expression non autorisée") from exc

    def default(self, *, default: T) -> T:
        """Retourne la valeur par défaut si elle est None."""
        return self.value if self.value is not None else default

    def null_if(self, *, test: str) -> T | None:
        """Retourne None si la valeur correspond au test."""
        is_ok = self._evaluate_test(f"value {test}")
        return None if is_ok else self.value


    @overload
    def cast(
        self,
        *,
        target_type: type[str],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: None = None,
    ) -> str:...
    @overload
    def cast(
        self,
        *,
        target_type: type[bool],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: None = None,
    ) -> bool:...
    @overload
    def cast(
        self,
        *,
        target_type: type[int],
        precision: int | None = None,
        scale: None = None,
        rounding: RoundingType | None = None,
        format_: None = None,
    ) -> int:...
    @overload
    def cast(
        self,
        *,
        target_type: type[float],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: None = None,
    ) -> float:...
    @overload
    def cast(
        self,
        *,
        target_type: type[Decimal],
        precision: int,
        scale: int,
        rounding: RoundingType | None = None,
        format_: None = None,
    ) -> Decimal:...
    @overload
    def cast(
        self,
        *,
        target_type: type[datetime],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: str = "%Y-%m-%dT%H:%M:%S",
    ) -> datetime:...
    @overload
    def cast(
        self,
        *,
        target_type: type[date],
        precision: None = None,
        scale: None = None,
        rounding: None = None,
        format_: str = "%Y-%m-%d",
    ) -> date:...
    def cast(
        self,
        *,
        target_type: type[Any],
        precision: int | None = None,
        scale: int | None = None,
        rounding: RoundingType | None = None,
        format_: str | None = None,
    ) -> Any:
        """Convertit la valeur en appliquant les paramètres du type cible.

        :param target_type: Type de destination.
        :type target_type: type[Any]
        :param precision: Nombre maximal de chiffres pour un décimal.
        :type precision: int | None
        :param scale: Nombre de chiffres après la virgule pour un décimal.
        :type scale: int | None
        :param rounding: Mode d'arrondi applicable aux conversions numériques.
        :type rounding: RoundingType | None
        :param format_: Format de lecture des dates.
        :type format_: str | None

        :returns: Valeur convertie vers le type cible.
        :rtype: Any

        :raises ValueError: Si la valeur ou les paramètres de conversion sont invalides.
        """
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
        """Effectue la conversion vers le type cible après validation des options.

        :param value: Valeur à convertir.
        :type value: str | int | float | Decimal | bool | date | datetime
        :param target_type: Type de destination.
        :type target_type: type[Any]
        :param rounding: Mode d'arrondi numérique.
        :type rounding: RoundingType | None
        :param precision: Précision demandée pour un décimal.
        :type precision: int | None
        :param scale: Nombre de décimales demandé.
        :type scale: int | None
        :param format_: Format de parsing temporel.
        :type format_: str | None

        :returns: Valeur convertie.
        :rtype: Any

        :raises TypeError: Si le type cible n'est pas pris en charge.
        :raises ValueError: Si les paramètres ou la conversion sont invalides.
        """
        supported_types = (str, bool, int, float, Decimal, date, datetime)
        if target_type not in supported_types:
            raise TypeError(f"Type cible non pris en charge : {target_type}")

        self.validate_cast_parameters(
            target_type,
            rounding,
            precision,
            scale,
            format_,
        )

        if target_type is bool:
            return self._cast_boolean(value)

        if target_type is int:
            return self._cast_integer(value, rounding)

        if target_type is Decimal:
            return self._cast_decimal(value, precision, scale, rounding)

        if target_type in (date, datetime):
            return self._cast_date(value, target_type, format_)

        return self._cast_simple(value, target_type)

    @staticmethod
    def validate_cast_parameters(
        target_type: type[Any],
        rounding: RoundingType | None,
        precision: int | None,
        scale: int | None,
        format_: str | None,
    ) -> None:
        """Vérifie la compatibilité des paramètres avec le type cible.

        :param target_type: Type de destination.
        :type target_type: type[Any]
        :param rounding: Mode d'arrondi demandé.
        :type rounding: RoundingType | None
        :param precision: Précision numérique.
        :type precision: int | None
        :param scale: Nombre de décimales.
        :type scale: int | None
        :param format_: Format de date.
        :type format_: str | None
        :raises ValueError: Si les paramètres sont incompatibles avec le type cible.
        """
        parameter_values = {
            "rounding": rounding,
            "precision": precision,
            "scale": scale,
            "format_": format_,
        }
        validation_rules: dict[type[Any], tuple[tuple[str, ...], str]] = {
            bool: (
                ("precision", "scale", "format_", "rounding"),
                "Paramètres incompatibles avec une conversion en bool",
            ),
            int: (
                ("format_",),
                "format_ est incompatible avec une conversion en int",
            ),
            Decimal: (
                ("format_",),
                "format_ est incompatible avec une conversion en Decimal",
            ),
            date: (
                ("rounding", "precision", "scale"),
                "Paramètres numériques incompatibles avec une conversion de date",
            ),
            datetime: (
                ("rounding", "precision", "scale"),
                "Paramètres numériques incompatibles avec une conversion de date",
            ),
            str: (
                ("rounding", "precision", "scale", "format_"),
                "Paramètres incompatibles avec le type cible",
            ),
            float: (
                ("rounding", "precision", "scale", "format_"),
                "Paramètres incompatibles avec le type cible",
            ),
        }
        parameters, message = validation_rules[target_type]
        if any(parameter_values[name] is not None for name in parameters):
            raise ValueError(message)

    @staticmethod
    def _cast_simple(value: T, target_type: type[Any]) -> Any:
        """Effectue les conversions simples vers texte ou nombre flottant.

        :param value: Valeur source.
        :type value: str | int | float | Decimal | bool | date | datetime
        :param target_type: Type cible pris en charge par cette conversion.
        :type target_type: type[Any]

        :returns: Valeur convertie.
        :rtype: Any

        :raises ValueError: Si la conversion échoue.
        :raises TypeError: Si le type cible n'est pas pris en charge.
        """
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

    def _cast_boolean(self, value: T) -> bool:
        """Convertit une valeur textuelle acceptée en booléen.

        :param value: Valeur à convertir.
        :type value: str | int | float | Decimal | bool | date | datetime

        :returns: Valeur booléenne correspondante.
        :rtype: bool

        :raises ValueError: Si la valeur ne représente pas un booléen accepté.
        """
        if str(value).lower() in ("true", "1", "yes"):
            return True
        if str(value).lower() in ("false", "0", "no"):
            return False
        raise ValueError(f"Impossible de caster la valeur en bool : {value}")

    @staticmethod
    def _rounding_mode(rounding: RoundingType | None) -> str:
        """Associe un mode métier à la constante d'arrondi Decimal.

        :param rounding: Mode demandé, ou ``None`` pour la troncature.
        :type rounding: RoundingType | None

        :returns: Constante de mode d'arrondi Decimal.
        :rtype: str

        :raises ValueError: Si le mode d'arrondi n'est pas pris en charge.
        """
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
        """Convertit une valeur en entier selon le mode d'arrondi indiqué.

        :param value: Valeur numérique à convertir.
        :type value: str | int | float | Decimal | bool | date | datetime
        :param rounding: Mode d'arrondi appliqué, ou ``None`` pour la troncature.
        :type rounding: RoundingType | None

        :returns: Valeur entière convertie.
        :rtype: int

        :raises ValueError: Si la valeur ne peut pas être convertie en entier.
        """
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
        """Convertit une valeur en décimal selon la précision et l'échelle.

        :param value: Valeur numérique à convertir.
        :type value: str | int | float | Decimal | bool | date | datetime
        :param precision: Nombre maximal de chiffres significatifs.
        :type precision: int | None
        :param scale: Nombre de chiffres après la virgule.
        :type scale: int | None
        :param rounding: Mode d'arrondi appliqué.
        :type rounding: RoundingType | None

        :returns: Valeur décimale convertie.
        :rtype: Decimal

        :raises ValueError: Si les paramètres ou la valeur dépassent les limites.
        """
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
        """Convertit une chaîne au format demandé en date ou datetime.

        :param value: Chaîne représentant la date.
        :type value: str | int | float | Decimal | bool | date | datetime
        :param target_type: Type temporel cible.
        :type target_type: type[date] | type[datetime]
        :param format_: Format de parsing requis.
        :type format_: str | None

        :returns: Date ou date-heure convertie.
        :rtype: date | datetime

        :raises ValueError: Si le format ou la chaîne n'est pas valide.
        """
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
