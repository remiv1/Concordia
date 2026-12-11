"""Tests pour les règles générales."""
from __future__ import annotations

from decimal import Decimal

import pytest

from functions.rules.general import General


@pytest.mark.parametrize(
    "left, right, expected",
    [
        pytest.param("concordia", "cord", True, id="chaine_contient"),
        pytest.param("concordia", "xyz", False, id="chaine_ne_contient_pas"),
        pytest.param(8, 3, True, id="nombres_positifs"),
        pytest.param(-7, -6, True, id="nombres_negatifs"),
        pytest.param(-8, 3, True, id="valeurs_absolues"),
        pytest.param(3, -8, False, id="valeur_absolue_insuffisante"),
        pytest.param(5, 0, True, id="entier_contient_zero"),
        pytest.param(Decimal("-7.5"), Decimal("-7"), True, id="decimal"),
        pytest.param(True, True, False, id="booleens_vrais"),
        pytest.param(False, 0, False, id="booleen_et_nombre"),
        pytest.param("8", 3, False, id="types_differents"),
    ],
)
def test_contains(left: str | int | float | Decimal | bool,
                  right: str | int | float | Decimal | bool,
                  expected: bool):
    """Vérifie la règle contains pour les chaînes, nombres et booléens."""
    assert General(right, left).contains() is expected # type: ignore


@pytest.mark.parametrize(
    "left, right, expected",
    [
        pytest.param("same", "same", True, id="equal_strings"),
        pytest.param("left", "right", False, id="different_strings"),
        pytest.param(Decimal("1.0"), Decimal("1.0"), True, id="equal_decimals"),
        pytest.param(1, 1.0, True, id="equal_numeric_types"),
    ],
)
def test_equal(left: str | int | float | Decimal, right: str | int | float | Decimal,
               expected: bool) -> None:
    """Vérifie l'égalité stricte entre les valeurs."""
    assert General(right, left).equal() is expected


@pytest.mark.parametrize(
    "left, right, expected",
    [
        pytest.param("same", "same", False, id="not_equal_same_strings"),
        pytest.param("left", "right", True, id="not_equal_different_strings"),
        pytest.param(Decimal("1.0"), Decimal("1.00"), False, id="not_equal_decimals"),
        pytest.param(1, 1.0, False, id="not_equal_numeric_types"),
    ],
)
def test_not_equal(left: str | int | float | Decimal, right: str | int | float | Decimal,
                   expected: bool) -> None:
    """Vérifie l'inégalité stricte entre les valeurs."""
    assert General(right, left).not_equal() is expected
