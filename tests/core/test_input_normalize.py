"""Tests de conversion des fichiers input."""
from io import BytesIO
import json
from pathlib import Path

import pytest
from openpyxl import Workbook

from exc.data import BadHeaderError, NonFlatDataError, NotSupportedFormatError
from functions.normalize import Dataset, convert_input

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.mark.parametrize(
    ("filename", "format_file", "expected"),
    [
        (
            "input.json",
            "json",
            [{"code": " A-1 ", "amount": 125, "description": " alpha "}],
        ),
        (
            "input.csv",
            "csv",
            [{"code": " A-1 ", "amount": "125", "description": " alpha "}],
        ),
        (
            "input.xlsx",
            "xlsx",
            [{"code": "A-1", "amount": 125, "description": "alpha"}],
        ),
    ],
)
def test_convert_supported_formats(
    filename: str,
    format_file: str,
    expected: Dataset,
) -> None:
    """Vérifie la conversion des trois formats supportés."""
    data = (FIXTURES_DIR / filename).read_bytes()

    assert convert_input(format_file=format_file, data=data) == expected


@pytest.mark.parametrize(
    ("format_file", "data", "exception"),
    [
        ("json", b"{", json.JSONDecodeError),
        ("json", b'{"code":"A-1"}', NonFlatDataError),
        ("json", b'[{"code":["A-1"]}]', NonFlatDataError),
        ("txt", b"contenu", NotSupportedFormatError),
    ],
)
def test_convert_rejects_invalid_inputs(
    format_file: str,
    data: bytes,
    exception: type[Exception],
) -> None:
    """Vérifie le rejet des formats et structures invalides."""
    with pytest.raises(exception):
        convert_input(format_file=format_file, data=data)


def test_convert_xlsx_rejects_non_string_headers() -> None:
    """Vérifie le rejet d'un classeur dont un en-tête est vide."""
    workbook = Workbook()
    worksheet = workbook.active
    assert worksheet is not None
    worksheet.append([None, "amount"])
    worksheet.append(["A-1", 125])
    data = BytesIO()
    workbook.save(data)

    with pytest.raises(BadHeaderError, match="en-têtes"):
        convert_input(format_file="xlsx", data=data.getvalue())
