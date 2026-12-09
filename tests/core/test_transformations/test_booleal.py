"""Test de transformations booleennes pour le module core."""
from __future__ import annotations

import pytest

from functions.transformation.booleal import Booleal

@pytest.mark.parametrize(
    "methode, param, value, expected",
    [
        pytest.param("not_", (), True, False, id="not True"),
        pytest.param("not_", (), False, True, id="not False"),
        pytest.param("and_", (True,), True, True, id="True and True"),
        pytest.param("and_", (True,), False, False, id="True and False"),
        pytest.param("and_", (False,), True, False, id="False and True"),
        pytest.param("and_", (False,), False, False, id="False and False"),
        pytest.param('or_', (True,), True, True, id="True or True"),
        pytest.param('or_', (True,), False, True, id="True or False"),
        pytest.param('or_', (False,), True, True, id="False or True"),
        pytest.param('or_', (False,), False, False, id="False or False"),
        pytest.param("xor_", (True,), True, False, id="True xor True"),
        pytest.param("xor_", (True,), False, True, id="True xor False"),
        pytest.param("xor_", (False,), True, True, id="False xor True"),
        pytest.param("xor_", (False,), False, False, id="False xor False"),
    ],
)
def test_booleal(methode: str, param: tuple[bool, ...], value: bool, expected: bool):
    """Test des transformations booleennes pour les valeurs booléennes. Les méthodes sont appelées
    comme elles les seront dans le moteur de Concordia."""
    booleal = Booleal(value)
    method = getattr(booleal, methode)
    assert method(*param) == expected

@pytest.mark.parametrize("value", [
    pytest.param(2, id="integer 2"),
    pytest.param(-1, id="integer -1"),
    pytest.param("toto", id="string toto"),
    pytest.param("", id="empty string"),
])
def test_booleal_rejects_invalid_values(value: int | str):
    """Test que Booleal rejette les valeurs non valides."""
    with pytest.raises(ValueError):
        Booleal(value)

@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param("true", False, id="string true"),
        pytest.param("TRUE", False, id="string TRUE"),
        pytest.param("1", False, id="string 1"),
        pytest.param("yes", False, id="string yes"),
        pytest.param("YES", False, id="string YES"),
        pytest.param("false", True, id="string false"),
        pytest.param("FALSE", True, id="string FALSE"),
        pytest.param("0", True, id="string 0"),
        pytest.param("no", True, id="string no"),
        pytest.param("NO", True, id="string NO"),
    ],
)
def test_booleal_accepts_valid_string_values(value: str, expected: bool):
    """Test l'interprétation des valeurs booléennes sous forme de chaînes."""
    booleal = Booleal(value)

    assert booleal.not_() == expected
