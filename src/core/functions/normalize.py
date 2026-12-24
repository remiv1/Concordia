"""Module pour la normalisation des inputs via l'API.

.. errorclass::
    - `NonFlatDataError`: Les données ne respectent pas la structure tabulaire attendue.
    - `NotSupportedFormatError`: Le format du fichier n'est pas pris en charge.
    - `BadHeaderError`: Les en-têtes de colonnes ne sont pas valides.
    - `WithoutActiveSheetError`: Le classeur ne contient pas de feuille active.

.. functions::
    - `convert_input`: Convertit un fichier importé en jeu de données normalisé.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import csv
import json
from typing import Any, cast
from decimal import Decimal
from io import BytesIO, StringIO

from openpyxl import load_workbook

from exc.data import (
    NonFlatDataError,
    NotSupportedFormatError,
    BadHeaderError,
    WithoutActiveSheetError,
)

type Scalar = str | int | float | bool | None
type Row = dict[str, Scalar]
type Dataset = list[Row]


def _validate_dataset(raw: Any) -> Dataset:
    """Valide que le dataset est plat."""
    if not isinstance(raw, list):
        raise NonFlatDataError("Le coeur du JSON doit être une liste de dictionnaires.")

    raw = cast(list[Any], raw)
    for row in raw:
        if not isinstance(row, dict):
            raise NonFlatDataError("Les éléments de la liste doivent être des dictionnaires.")
        row = cast(dict[Any, Any], row)
        if not all(isinstance(key, str) for key in row):
            raise NonFlatDataError(
                "Les clés des dictionnaires doivent être des chaînes de caractères."
            )
        if not all(
            value is None or isinstance(value, (str, int, float, bool))
            for value in row.values()
        ):
            raise NonFlatDataError(
                "Les valeurs des dictionnaires doivent être de type scalaire."
            )
    return cast(Dataset, raw)


def _from_xlsx(data: bytes) -> Dataset:
    """Normalise les données pour le format Excel."""
    wb = load_workbook(
        filename=BytesIO(data),
        read_only=True,
        data_only=True,
    )
    ws = wb.active
    if ws is None:
        raise WithoutActiveSheetError(
            "Le fichier Excel ne contient pas de feuille active."
        )
    rows = ws.iter_rows(values_only=True)
    try:
        headers = next(rows)
    except StopIteration as e:
        raise BadHeaderError("Le fichier Excel ne contient pas de lignes.") from e
    if not all(isinstance(header, str) for header in headers):
        raise BadHeaderError(
            "Les en-têtes des colonnes doivent être des chaînes de caractères."
        )
    datas = [
        dict(zip(headers, row))
        for row in rows
    ]
    for row in datas:
        for key, value in row.items():
            match value:
                case int() | float() | None:
                    continue
                case str():
                    row[key] = value.strip()
                case Decimal():
                    row[key] = float(value)
                case _:
                    row[key] = str(value)
    return _validate_dataset(datas)


def _from_json(data: bytes) -> Dataset:
    """Normalise les données pour le format JSON."""
    raw = json.loads(data.decode("utf-8"))
    return _validate_dataset(raw)


def _from_csv(data: bytes) -> Dataset:
    """Normalise les données pour le format CSV."""
    text = data.decode("utf-8-sig")
    raw = list(csv.DictReader(StringIO(text)))
    return _validate_dataset(raw)


def convert_input(format_file: str, data: bytes) -> Dataset:
    """Normalise les données de l'input."""
    match format_file:
        case "xlsx":
            return _from_xlsx(data)
        case "json":
            return _from_json(data)
        case "csv":
            return _from_csv(data)
        case _:
            raise NotSupportedFormatError(f"Format de fichier non supporté : {format_file}")
