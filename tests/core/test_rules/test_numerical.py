"""Tests pour les règles numériques."""
from __future__ import annotations

from decimal import Decimal
from typing import Literal

import pytest

from functions.rules.numerical import Numeric, Numerical


@pytest.mark.parametrize(
    "method_name, left, right, equal_allowed, expected",
    [
        pytest.param("less_than", 1, 2, False, True, id="less_than_true"),
        pytest.param("less_than", 2, 1, False, False, id="less_than_false"),
        pytest.param("less_than", 1, 1, False, False, id="less_than_equal_disallowed"),
        pytest.param("less_than", 1, 1, True, True, id="less_than_equal_allowed"),
        pytest.param("greater_than", 2, 1, False, True, id="greater_than_true"),
        pytest.param("greater_than", 1, 2, False, False, id="greater_than_false"),
        pytest.param("greater_than", 1, 1, False, False, id="greater_than_equal_disallowed"),
        pytest.param("greater_than", 1, 1, True, True, id="greater_than_equal_allowed"),
        pytest.param("less_than", -2, -1, False, True, id="less_than_negative"),
        pytest.param("greater_than", -1, -2, False, True, id="greater_than_negative"),
    ],
)
def test_numeric_comparisons(
    method_name: str,
    left: int,
    right: int,
    equal_allowed: bool,
    expected: bool,
) -> None:
    """Vérifie les comparaisons numériques et la gestion de l'égalité."""
    rules = Numerical(left, right)
    assert getattr(rules, method_name)(equal_allowed=equal_allowed) is expected


@pytest.mark.parametrize(
    "rules, type_, value, expected",
    [
        pytest.param(Numerical(5, 4), "ABSOLUTE", 1, True, id="int_absolute"),
        pytest.param(Numerical(5.0, 4.0), "ABSOLUTE", 1.0, True, id="float_absolute"),
        pytest.param(
            Numerical(Decimal("5"), Decimal("4")),
            "ABSOLUTE",
            Decimal("1"),
            True,
            id="decimal_absolute",
        ),
        pytest.param(Numerical(5, 4), "RELATIVE", 0.25, True, id="int_relative"),
        pytest.param(Numerical(5.0, 4.0), "RELATIVE", 0.25, True, id="float_relative"),
        pytest.param(
            Numerical(Decimal("5"), Decimal("4")),
            "RELATIVE",
            Decimal("0.25"),
            True,
            id="decimal_relative",
        ),
        pytest.param(Numerical(5, 4), "ABSOLUTE", 0.99, False, id="absolute_exceeded"),
        pytest.param(Numerical(5, 4), "RELATIVE", 0.249, False, id="relative_exceeded"),
        pytest.param(Numerical(-5, -4), "RELATIVE", 0.25, True, id="relative_negative_values"),
        pytest.param(Numerical(4, 4), "ABSOLUTE", 0, True, id="absolute_zero_difference"),
    ],
)
def test_tolerance_for_supported_numeric_types(
    rules: Numerical,
    type_: Literal["RELATIVE", "ABSOLUTE"],
    value: Numeric,
    expected: bool,
) -> None:
    """Vérifie les tolérances absolues et relatives pour chaque type numérique."""
    assert rules.tolerance(type_=type_, value=value) is expected


def test_tolerance_rejects_different_operand_types() -> None:
    """Vérifie que la tolérance refuse des types différents."""
    with pytest.raises(TypeError, match="identiques"):
        Numerical(1, 1.0).tolerance(  # type: ignore[call-overload]
            type_="ABSOLUTE",
            value=1,
        )


def test_relative_tolerance_rejects_zero_right_operand() -> None:
    """Vérifie que la tolérance relative refuse un dénominateur nul."""
    with pytest.raises(ValueError, match="Division par zéro"):
        Numerical(1, 0).tolerance(type_="RELATIVE", value=0.1)
