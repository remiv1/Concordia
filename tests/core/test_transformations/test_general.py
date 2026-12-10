"""Tests for general transformations."""
from __future__ import annotations

from typing import Any
from decimal import Decimal
from datetime import date, datetime

import pytest

from functions.transformation import GeneralTransfo, get_class_and_method
from functions.transformation.general import RoundingType

@pytest.mark.parametrize(
    "method, value, kwargs, expected",
    [
        pytest.param("default", None, {"default": 5}, 5, id="default_none"),
        pytest.param("default", 10, {"default": 5}, 10, id="default_value"),
        pytest.param("default", None, {"default": "string"}, "string", id="default_none_string"),
        pytest.param("default", "param", {"default": "val"}, "param", id="default_value_string"),
        pytest.param("default", None, {"default": float(1)}, 1.0, id="default_none_float"),
        pytest.param("null_if", 5, {"test": "== 5"}, None, id="null_if égal vrai"),
        pytest.param("null_if", 10, {"test": "== 5"}, 10, id="null_if égal faux"),
        pytest.param("null_if", 10, {"test": "> 5"}, None, id="null_if supérieur vrai"),
        pytest.param("null_if", 1.0, {"test": "== 1.0"}, None, id="null_if flottant vrai"),
        pytest.param("null_if", "string", {"test": "== 'string'"}, None, id="null_if string vrai"),
        pytest.param("null_if", "param", {"test": "== 'val'"}, "param", id="null_if string faux"),
        pytest.param("null_if", "admin", {"test": "in ('admin', 'user')"}, None, id="appartenance"),
        pytest.param(
            "null_if",
            "guest",
            {"test": "not in ('admin', 'user')"},
            None,
            id="non appartenance",
        ),
        pytest.param("null_if", 5, {"test": "< 10 < 20"}, None, id="comparaison chainee"),
    ],
)
def test_general_transformations(method: str, value: Any, kwargs: dict[str, Any], expected: Any):
    """Test des transformations générales."""
    cls, meth = get_class_and_method(method)
    assert cls == GeneralTransfo
    assert meth == method

    general = GeneralTransfo(value)
    result = getattr(general, method)(**kwargs)
    assert result == expected

@pytest.mark.parametrize(
    "test",
    [
        pytest.param("+ 1", id="operation arithmetique"),
        pytest.param("== len('x')", id="appel de fonction"),
        pytest.param("== unknown", id="nom inconnu"),
    ],
)
def test_null_if_rejects_unauthorized_expressions(test: str):
    """Test que null_if rejette les expressions non autorisées."""
    with pytest.raises(ValueError):
        GeneralTransfo(1).null_if(test=test)

@pytest.mark.parametrize(
    "value, target_type, expected",
    [
        pytest.param(42, str, "42", id="int vers str"),
        pytest.param("3.14", float, 3.14, id="str vers float"),
        pytest.param(0, bool, False, id="zero vers bool"),
        pytest.param(1, bool, True, id="un vers bool"),
    ],
)
def test_cast_simple(value: Any, target_type: type, expected: Any):
    """Test la transformation cast simple."""
    assert GeneralTransfo(value).cast(target_type=target_type) == expected

@pytest.mark.parametrize(
    "value, rounding, expected",
    [
        pytest.param("3.9", None, 3, id="arrondi par defaut"),
        pytest.param("3.9", RoundingType.TRUNCATE, 3, id="troncature positive"),
        pytest.param("3.1", RoundingType.CEILING, 4, id="plafond positif"),
        pytest.param("3.9", RoundingType.FLOOR, 3, id="plancher positif"),
        pytest.param("-3.9", RoundingType.TRUNCATE, -3, id="troncature negative"),
        pytest.param("-3.9", RoundingType.CEILING, -3, id="plafond negatif"),
        pytest.param("-3.1", RoundingType.FLOOR, -4, id="plancher negatif"),
        pytest.param(True, None, 1, id="booleen vrai"),
        pytest.param(False, None, 0, id="booleen faux"),
    ],
)
def test_cast_integer(value: Any, rounding: RoundingType | None, expected: Any):
    """Test la transformation cast en entier avec différents modes d'arrondi."""
    assert GeneralTransfo(value).cast(
        target_type=int,
        rounding=rounding,
    ) == expected

@pytest.mark.parametrize(
    "value, precision, scale, rounding, expected",
    [
        pytest.param(
            "123.456",
            5,
            2,
            RoundingType.TRUNCATE,
            Decimal("123.45"),
            id="decimal tronque",
        ),
        pytest.param(
            "123.451",
            5,
            2,
            RoundingType.CEILING,
            Decimal("123.46"),
            id="decimal plafond",
        ),
        pytest.param(
            "-123.451",
            5,
            2,
            RoundingType.FLOOR,
            Decimal("-123.46"),
            id="decimal plancher negatif",
        ),
        pytest.param(
            "0",
            3,
            2,
            None,
            Decimal("0.00"),
            id="decimal zero avec echelle",
        ),
    ],
)
def test_cast_decimal(
    value: Any,
    precision: int,
    scale: int,
    rounding: RoundingType | None,
    expected: Decimal,
):
    """Test la transformation cast en Decimal avec différents paramètres."""
    assert GeneralTransfo(value).cast(
        target_type=Decimal,
        precision=precision,
        scale=scale,
        rounding=rounding,
    ) == expected

@pytest.mark.parametrize(
    "precision, scale",
    [
        pytest.param(None, 2, id="precision absente"),
        pytest.param(5, None, id="scale absente"),
        pytest.param(0, 0, id="precision nulle"),
        pytest.param(3, -1, id="scale negative"),
        pytest.param(3, 4, id="scale superieure a precision"),
    ],
)
def test_cast_decimal_rejects_invalid_precision_and_scale(precision: int | None, scale: int | None):
    """Test que la transformation cast en Decimal rejette les précisions et échelles invalides."""
    with pytest.raises(ValueError):
        GeneralTransfo("1.23").cast( # type: ignore
            target_type=Decimal,
            precision=precision, # type: ignore
            scale=scale, # type: ignore
        )

def test_cast_decimal_rejects_precision_overflow():
    """Test que la transformation cast en Decimal rejette les valeurs dépassant la précision."""
    with pytest.raises(ValueError, match="dépasse la précision"):
        GeneralTransfo("1234.56").cast(
            target_type=Decimal,
            precision=5,
            scale=2,
        )

@pytest.mark.parametrize(
    "value, target_type, format_, expected",
    [
        pytest.param(
            "2026-12-09",
            date,
            "%Y-%m-%d",
            date(2026, 12, 9),
            id="chaine vers date",
        ),
        pytest.param(
            "2026-12-09 08:15:30",
            datetime,
            "%Y-%m-%d %H:%M:%S",
            datetime(2026, 12, 9, 8, 15, 30),
            id="chaine vers datetime",
        ),
    ],
)
def test_cast_date(value: str, target_type: type, format_: str, expected: date | datetime):
    """Test la transformation cast en date et datetime avec différents formats."""
    assert GeneralTransfo(value).cast(
        target_type=target_type,
        format_=format_,
    ) == expected

@pytest.mark.parametrize(
    "target_type, params",
    [
        pytest.param(str, {"precision": 3}, id="precision avec str"),
        pytest.param(float, {"scale": 2}, id="scale avec float"),
        pytest.param(bool, {"rounding": RoundingType.FLOOR}, id="arrondi avec bool"),
        pytest.param(int, {"format_": "%Y-%m-%d"}, id="format avec int"),
        pytest.param(
            Decimal,
            {"precision": 5, "scale": 2, "format_": "x"},
            id="format avec decimal",
        ),
    ],
)
def test_cast_rejects_incompatible_parameters(target_type: type, params: dict[str, Any]):
    """Test que la transformation cast rejette les paramètres incompatibles."""
    with pytest.raises(ValueError):
        GeneralTransfo("1").cast(target_type=target_type, **params)

def test_cast_rejects_none():
    """Test que la transformation cast rejette une valeur None."""
    with pytest.raises(ValueError, match="valeur None"):
        GeneralTransfo(None).cast(target_type=str)


def test_cast_rejects_unsupported_target_type():
    """Test que la transformation cast rejette un type cible non pris en charge."""
    with pytest.raises(TypeError, match="Type cible non pris en charge"):
        GeneralTransfo("1").cast(target_type=list) # type: ignore
