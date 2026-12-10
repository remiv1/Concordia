"""Test de transformations de dates pour le module core."""
from __future__ import annotations

import pytest

from functions.transformation import DatalTransfo, get_class_and_method

@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param("2026-12-09", "2026-12-01", id="start of month for December"),
        pytest.param("2024-01-01", "2024-01-01", id="start of month for January"),
    ],
)
def test_start_month(value: str, expected: str):
    """Test que la transformation start_month renvoie le premier jour du mois."""
    cls, method = get_class_and_method("start_of_month")
    assert cls == DatalTransfo
    datal = DatalTransfo(value)
    start_of_month = getattr(datal, "start_of_month")
    assert start_of_month() == expected
    assert method == "start_of_month"

@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param("2026-12-09", "2026-12-31", id="end of month for December"),
        pytest.param("2024-01-01", "2024-01-31", id="end of month for January"),
    ],
)
def test_end_month(value: str, expected: str):
    """Test que la transformation end_month renvoie le dernier jour du mois."""
    cls, method = get_class_and_method("end_of_month")
    assert cls == DatalTransfo
    datal = DatalTransfo(value)
    end_of_month = getattr(datal, "end_of_month")
    assert end_of_month() == expected
    assert method == "end_of_month"

@pytest.mark.parametrize(
    "value, format_, expected",
    [
        pytest.param("2026-12-09", "%Y-%m-%d", "2026-12-09", id="format Y-m-d for December"),
        pytest.param("2024-01-01", "%Y-%m-%d", "2024-01-01", id="format Y-m-d for January"),
        pytest.param("2023-07-15", "%d/%m/%y", "15/07/23", id="format d/m/y for July"),
        pytest.param(
            "2022-11-05 15:32:03", "%B %d, %Y", "November 05, 2022", id="format B d, Y for November"
        ),
    ],
)
def test_formater(value: str, format_: str, expected: str):
    """Test que la transformation formater renvoie la date formatée correctement."""
    cls, method = get_class_and_method("formater")
    assert cls == DatalTransfo
    assert method == "formater"
    datal = DatalTransfo(value)
    formater = getattr(datal, "formater")
    assert formater(format_) == expected

@pytest.mark.parametrize(
    "value, expected, params",
    [
        pytest.param(
            "2026-06-01", "2027-01-01", {"months": 7}, id="add 7 months cross-years"
        ),
        pytest.param(
            "2026-06-01", "2026-06-06", {"days": 5}, id="add 5 days"
        ),
        pytest.param(
            "2026-06-01", "2026-08-01", {"months": 2}, id="add 2 months"
        ),
        pytest.param(
            "2026-06-01", "2028-06-01", {"years": 2}, id="add 2 years"
        ),
        pytest.param(
            "2026-05-31", "2026-06-30", {"months": 1}, id="add 1 month end-of-month"
        ),
        pytest.param(
            "2024-01-31", "2024-02-29", {"months": 1}, id="add 1 month leap-year"
        ),
        pytest.param(
            "2024-02-29", "2024-03-29", {"months": 1}, id="add 1 month from leap-day"
        ),
        pytest.param(
            "2025-01-29", "2025-02-28", {"months": 1}, id="add 1 month non-leap-year"
        ),
        pytest.param(
            "2026-06-01", "2029-01-03", {"years": 2, "months": 7, "days": 2}, id="add combination"
        ),
        pytest.param(
            "2024-02-29", "2025-02-28", {"years": 1}, id="add 1 year from leap-day"
        ),
        pytest.param(
            "2024-02-29", "2028-02-29", {"years": 4}, id="add 4 years from leap-day"
        ),
        pytest.param(
            "2026-03-31", "2026-02-28", {"months": -1}, id="subtract 1 month"
        )
    ]
)
def test_add(value: str, expected: str, params: dict[str, int]):
    """Test que la transformation add renvoie la date attendue après ajout."""
    cls, method = get_class_and_method("date_add")
    assert cls == DatalTransfo
    assert method == "add"
    datal = DatalTransfo(value)
    add = getattr(datal, "add")
    assert add(**params) == expected
