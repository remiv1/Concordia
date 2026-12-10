"""Tests pour les règles de données de type date."""
from __future__ import annotations

import pytest

from functions.rules import DatalRules

@pytest.mark.parametrize(
    "method_name, left, right, params, expected",
    [
        pytest.param(
            "tolerance",
            "2024-06-01",
            "2024-06-02",
            {"days": 1},
            True,
            id="tolerance_1_day_true",
        ),
        pytest.param(
            "tolerance",
            "2024-06-01",
            "2024-06-03",
            {"days": 1},
            False,
            id="tolerance_1_day_false",
        ),
        pytest.param(
            "tolerance",
            "2024-06-01",
            "2022-02-28",
            {"years": 2, "months": 3, "days": 4},
            True,
            id="tolerance_2_years_3_monthes_4_days_true",
        ),
        pytest.param(
            "tolerance",
            "2024-06-01",
            "2022-02-27",
            {"years": 2, "months": 3, "days": 4},
            False,
            id="tolerance_2_years_3_monthes_4_days_false",
        ),
        pytest.param(
            "date_before",
            "2024-06-01",
            "2024-06-02",
            {"equal_allowed": False},
            True,
            id="before_false",
        ),
        pytest.param(
            "date_before",
            "2024-06-01",
            "2024-06-01",
            {"equal_allowed": True},
            True,
            id="before_equal_true",
        ),
        pytest.param(
            "date_after",
            "2024-06-02",
            "2024-06-01",
            {"equal_allowed": False},
            True,
            id="after_false",
        ),
        pytest.param(
            "date_after",
            "2024-06-01",
            "2024-06-01",
            {"equal_allowed": True},
            True,
            id="after_equal_true",
        ),
    ]
)
def test_datal_rules(
    method_name: str,
    left: str,
    right: str,
    params: dict[str, bool],
    expected: bool,
):
    """Test des règles de données de type date pour les méthodes date_before et date_after."""
    rules = DatalRules(left, right)
    method = getattr(rules, method_name)
    assert method(**params) == expected
