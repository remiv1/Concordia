"""Test des transformations numériques pour le module core."""
from __future__ import annotations
from decimal import Decimal

import pytest

from functions.transformation import NumericalTransfo, get_class_and_method

@pytest.mark.parametrize(
    "method, value, params, expected",
    [
        pytest.param("abs", -5, {}, 5, id="abs of -5"),
        pytest.param("negate", 5, {}, -5, id="negate of 5"),
        pytest.param(
            "clamp", 10, {"min_value": 0, "max_value": 5}, 5, id="clamp 10 between 0 and 5"
        ),
        pytest.param("add", 5, {"increment": 3}, 8, id="add 3 to 5"),
        pytest.param("subtract", 5, {"decrement": 3}, 2, id="subtract 3 from 5"),
        pytest.param("multiply", 5, {"factor": 3}, 15, id="multiply 5 by 3"),
        pytest.param("divide", 6, {"divisor": 3}, 2, id="divide 6 by 3"),
    ]
)
def test_numerical(
    method: str,
    value: int|float|Decimal,
    params: dict[str, int|float|Decimal],
    expected: int|float|Decimal):
    """Test de base pour la classe Numerical."""
    cls, method_name = get_class_and_method(method)
    assert cls == NumericalTransfo
    assert method_name == method

    num = NumericalTransfo(value)
    method_to_call = getattr(num, method)
    assert method_to_call(**params) == expected

@pytest.mark.parametrize(
    "method, value, params, type_",
    [
        pytest.param(
            "add", int(0), {"increment": int(1)}, int, id="type int"
        ),
        pytest.param(
            "add", float(0), {"increment": float(1.0)}, float, id="type float"
        ),
        pytest.param(
            "add", Decimal(0), {"increment": Decimal(1)}, Decimal, id="type Decimal"
        ),
        pytest.param(
            "subtract", int(0), {"decrement": int(1)}, int, id="type default int"
        ),
        pytest.param(
            "subtract", float(0), {"decrement": float(1.0)}, float, id="type default float"
        ),
        pytest.param(
            "subtract", Decimal(0), {"decrement": Decimal(1)}, Decimal, id="type default Decimal"
        ),
        pytest.param(
            "multiply", int(0), {"factor": int(1)}, int, id="type multiply int"
        ),
        pytest.param(
            "multiply", float(0), {"factor": float(1.0)}, float, id="type multiply float"
        ),
        pytest.param(
            "multiply", Decimal(0), {"factor": Decimal(1)}, Decimal, id="type multiply Decimal"
        ),
        pytest.param(
            "divide", int(1), {"divisor": int(1)}, int, id="type divide int"
        ),
        pytest.param(
            "divide", float(1), {"divisor": float(1.0)}, float, id="type divide float"
        ),
        pytest.param(
            "divide", Decimal(1), {"divisor": Decimal(1)}, Decimal, id="type divide Decimal"
        ),
    ]
)
def test_type(
    method: str,
    value: int|float|Decimal,
    params: dict[str, int|float|Decimal],
    type_: type,
):
    """Test que la transformation type renvoie le type correct."""
    cls, method_name = get_class_and_method(method)
    assert cls == NumericalTransfo
    assert method_name == method
    numerical = NumericalTransfo(value)
    method_to_call = getattr(numerical, method)
    value = method_to_call(**params)
    assert isinstance(value, type_)

@pytest.mark.parametrize(
    "method, value, params, error",
    [
        pytest.param(
            "add", int(0), {"increment": float(1.0)}, TypeError, id="type mismatch int + float"
        ),
        pytest.param(
            "subtract", float(0), {"decrement": int(1)}, TypeError, id="type mismatch float - int"
        ),
        pytest.param(
            "multiply", Decimal(0), {"factor": int(1)}, TypeError, id="type mismatch Decimal * int"
        ),
        pytest.param(
            "divide", int(1), {"divisor": float(1.0)}, TypeError, id="type mismatch int / float"
        ),
    ]
)
def test_type_error(
    method: str,
    value: int|float|Decimal,
    params: dict[str, int|float|Decimal],
    error: type,
):
    """Test que la transformation lève une TypeError en cas de types incompatibles."""
    cls, method_name = get_class_and_method(method)
    assert cls == NumericalTransfo
    assert method_name == method
    numerical = NumericalTransfo(value)
    method_to_call = getattr(numerical, method)
    with pytest.raises(error):
        method_to_call(**params)
