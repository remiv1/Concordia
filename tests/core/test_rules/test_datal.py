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
            "date_before",
            "2024-06-01",
            "2024-06-01",
            {"equal_allowed": False},
            False,
            id="before_equal_false",
        ),
        pytest.param(
            "date_before",
            "2024-06-02",
            "2024-06-01",
            {"equal_allowed": False},
            False,
            id="before_later_false",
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
        pytest.param(
            "date_after",
            "2024-06-01",
            "2024-06-01",
            {"equal_allowed": False},
            False,
            id="after_equal_false",
        ),
        pytest.param(
            "date_after",
            "2024-06-01",
            "2024-06-02",
            {"equal_allowed": False},
            False,
            id="after_earlier_false",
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

def test_date_max_equal():
    """Teste que la date égale est bien calculée."""
    rules = DatalRules("2024-06-01 12:00:00", "2022-02-28 11:59:58")
    assert rules.tolerance(years=2, months=3, days=4, seconds=2) is True
    assert rules.tolerance(years=2, months=3, days=4, seconds=1) is False
    rules = DatalRules("2024-06-01 12:00:00", "2026-09-05 12:00:02")
    assert rules.tolerance(years=2, months=3, days=4, seconds=2) is True
    assert rules.tolerance(years=2, months=3, days=4, seconds=1) is False

def test_tolerance_clamps_month_end():
    """Vérifie que les mois incomplets sont ramenés au dernier jour valide."""
    rules = DatalRules("2024-01-31 00:00:00", "2024-02-29 00:00:00")
    assert rules.tolerance(months=1) is True

    rules = DatalRules("2024-01-31 00:00:00", "2024-03-01 00:00:00")
    assert rules.tolerance(months=1) is False


@pytest.mark.parametrize(
    "left, right, params, expected",
    [
        pytest.param(
            "2024-01-01 11:00:00",
            "2024-01-01 10:00:00",
            {"hours": 1},
            True,
            id="tolerance_1_hour",
        ),
        pytest.param(
            "2024-01-01 10:01:00",
            "2024-01-01 10:00:00",
            {"minutes": 1},
            True,
            id="tolerance_1_minute",
        ),
        pytest.param(
            "2024-01-01 10:01:01",
            "2024-01-01 10:00:00",
            {"minutes": 1},
            False,
            id="tolerance_minute_exceeded",
        ),
        pytest.param(
            "2025-02-28",
            "2024-02-29",
            {"years": 1},
            True,
            id="tolerance_year_from_leap_day",
        ),
    ],
)
def test_tolerance_additional_calendar_units(
    left: str,
    right: str,
    params: dict[str, int],
    expected: bool,
) -> None:
    """Vérifie les heures, minutes et l'ajout d'une année depuis un jour bissextile."""
    assert DatalRules(left, right).tolerance(**params) is expected
