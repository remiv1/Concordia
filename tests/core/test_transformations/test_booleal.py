"""Test de transformations booleennes pour le module core."""
from __future__ import annotations

import pytest

from functions.transformation.booleal import Booleal

@pytest.mark.parametrize(
    "methode, param, value, expected",
    [
        ("not_", (), True, False),
        ("not_", (), False, True),
        ("and_", (True,), True, True),
        ("and_", (True,), False, False),
        ("and_", (False,), True, False),
        ("and_", (False,), False, False),
        ('or_', (True,), True, True),
        ('or_', (True,), False, True),
        ('or_', (False,), True, True),
        ('or_', (False,), False, False),
        ("xor_", (True,), True, False),
        ("xor_", (True,), False, True),
        ("xor_", (False,), True, True),
        ("xor_", (False,), False, False),
    ],
)
def test_booleal(methode: str, param: tuple[bool, ...], value: bool, expected: bool):
    """Test des transformations booleennes pour les valeurs booléennes. Les méthodes sont appelées
    comme elles les seront dans le moteur de Concordia."""
    booleal = Booleal(value)
    method = getattr(booleal, methode)
    assert method(*param) == expected

@pytest.mark.parametrize("value", [2, -1, "toto", ""])
def test_booleal_rejects_invalid_values(value: int | str):
    """Test que Booleal rejette les valeurs non valides."""
    with pytest.raises(ValueError):
        Booleal(value)

@pytest.mark.parametrize(
    "value, expected",
    [
        ("true", False),
        ("TRUE", False),
        ("1", False),
        ("yes", False),
        ("YES", False),
        ("false", True),
        ("FALSE", True),
        ("0", True),
        ("no", True),
        ("NO", True),
    ],
)
def test_booleal_accepts_valid_string_values(value: str, expected: bool):
    """Test l'interprétation des valeurs booléennes sous forme de chaînes."""
    booleal = Booleal(value)

    assert booleal.not_() == expected
