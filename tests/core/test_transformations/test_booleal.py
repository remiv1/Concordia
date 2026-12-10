"""Test de transformations booleennes pour le module core."""
from __future__ import annotations

from typing import cast

import pytest

from functions.transformation import BoolealTransfo, get_class_and_method

@pytest.mark.parametrize(
    "methode, param, value, expected",
    [
        pytest.param("not", (), True, False, id="not True"),
        pytest.param("not", (), False, True, id="not False"),
        pytest.param("and", (True,), True, True, id="True and True"),
        pytest.param("and", (True,), False, False, id="True and False"),
        pytest.param("and", (False,), True, False, id="False and True"),
        pytest.param("and", (False,), False, False, id="False and False"),
        pytest.param('or', (True,), True, True, id="True or True"),
        pytest.param('or', (True,), False, True, id="True or False"),
        pytest.param('or', (False,), True, True, id="False or True"),
        pytest.param('or', (False,), False, False, id="False or False"),
        pytest.param("xor", (True,), True, False, id="True xor True"),
        pytest.param("xor", (True,), False, True, id="True xor False"),
        pytest.param("xor", (False,), True, True, id="False xor True"),
        pytest.param("xor", (False,), False, False, id="False xor False"),
    ],
)
def test_booleal_and_his_mapper(methode: str, param: tuple[bool, ...], value: bool, expected: bool):
    """Test des transformations booleennes pour les valeurs booléennes. Les méthodes sont appelées
    comme elles les seront dans le moteur de Concordia."""
    cls, method_name = get_class_and_method(methode)
    Classe = cast(type[BoolealTransfo], cls) # pylint: disable=C0103
    booleal = Classe(value)
    method = getattr(booleal, method_name)
    assert method(*param) == expected
    assert cls == BoolealTransfo
    assert method_name == methode + "_"

@pytest.mark.parametrize("value", [
    pytest.param(2, id="integer 2"),
    pytest.param(-1, id="integer -1"),
    pytest.param("toto", id="string toto"),
    pytest.param("", id="empty string"),
])
def test_booleal_rejects_invalid_values(value: int | str):
    """Test que Booleal rejette les valeurs non valides."""
    with pytest.raises(ValueError):
        BoolealTransfo(value)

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
    booleal = BoolealTransfo(value)

    assert booleal.not_() == expected
