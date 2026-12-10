"""Tests pour les règles booléennes."""
from __future__ import annotations

import pytest

from functions.rules import BoolealRules

@pytest.mark.parametrize(
    "method_name, left, right, expected",
    [
        pytest.param("and_", True, True, True, id="and_true_true"),
        pytest.param("and_", True, False, False, id="and_true_false"),
        pytest.param("or_", True, False, True, id="or_true_false"),
        pytest.param("or_", False, False, False, id="or_false_false"),
        pytest.param("xor_", True, False, True, id="xor_true_false"),
        pytest.param("xor_", True, True, False, id="xor_true_true"),
    ]
)
def test_boolean_rules(method_name: str, left: bool, right: bool, expected: bool):
    """Test des règles booléennes pour les méthodes and_, or_ et xor logique."""
    rules = BoolealRules(left, right)
    method = getattr(rules, method_name)
    assert method() == expected
