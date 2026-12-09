"""Test de transformations de dates pour le module core."""
from __future__ import annotations

import pytest

from functions.transformation.datal import Datal

@pytest.mark.parametrize(
    "value, expected",
    [
        ("2026-12-09", "2026-12-01"),
        ("2024-01-01", "2024-01-01"),
    ],
)
def test_start_month(value: str, expected: str):
    """Test que la transformation start_month renvoie le premier jour du mois."""
    datal = Datal(value)
    start_of_month = getattr(datal, "start_of_month")
    assert start_of_month() == expected

@pytest.mark.parametrize(
    "value, expected",
    [
        ("2026-12-09", "2026-12-31"),
        ("2024-01-01", "2024-01-31"),
    ],
)
def test_end_month(value: str, expected: str):
    """Test que la transformation end_month renvoie le dernier jour du mois."""
    datal = Datal(value)
    end_of_month = getattr(datal, "end_of_month")
    assert end_of_month() == expected

@pytest.mark.parametrize(
    "value, format_, expected",
    [
        ("2026-12-09", "%Y-%m-%d", "2026-12-09"),
        ("2024-01-01", "%Y-%m-%d", "2024-01-01"),
        ("2023-07-15", "%d/%m/%y", "15/07/23"),
        ("2022-11-05 15:32:03", "%B %d, %Y", "November 05, 2022"),
    ],
)
def test_formater(value: str, format_: str, expected: str):
    """Test que la transformation formater renvoie le premier jour du mois."""
    datal = Datal(value)
    formater = getattr(datal, "formater")
    assert formater(format_) == expected
