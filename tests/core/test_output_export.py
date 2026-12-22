"""Vérifie les exports téléchargeables du port Output."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from api_output.main import get_app
from functions.export import ExportError, prepare_export, serialize_export
from models.contracts.run import RunResults
from repositories.run import RunRepository


def _decision(left: list[int], right: list[int], status: str = "match") -> dict[str, Any]:
    return {
        "left": left,
        "right": right,
        "score": "90",
        "status": status,
        "reason": "threshold_reached" if status == "match" else "equal_score",
        "rule_results": {},
        "missing_fields": {},
        "left_operations": [
            {"line": line, "data": {"line": f"L{line}", "valeur": "été, d'Azur\nfin"}}
            for line in left
        ],
        "right_operations": [
            {"line": line, "data": {"id": f"R{line}", "vide": "", "nul": None}}
            for line in right
        ],
    }


@pytest.fixture
def results() -> RunResults:
    """Fournit des matchs simples, groupés et une proposition ambiguë."""
    return RunResults.model_validate({
        "decisions": [
            _decision([1], [1]),
            _decision([2], [2, 3]),
            _decision([3, 4], [4, 5]),
            _decision([5], [6], "ambiguous"),
        ],
        "matches": 3,
        "ambiguous": 1,
        "unmatched_left": [{"line": 5, "data": {"line": "L5"}}],
        "unmatched_right": [{"line": 6, "data": {"id": "R6"}}],
    })


@pytest.fixture(autouse=True)
def bearer_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fournit le jeton attendu par le middleware des API."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "jeton-de-test")


def test_formats_restituent_les_memes_operations(results: RunResults) -> None: # pylint: disable=W0621
    """Les formats conservent les groupes, les chaînes spéciales et les valeurs nulles."""
    columns, rows = prepare_export(results)
    assert len(rows) == 9
    json_rows = json.loads(serialize_export(results, "json"))
    assert json_rows == rows
    csv_rows = list(csv.DictReader(io.StringIO(serialize_export(results, "csv").decode())))
    assert csv_rows == [{key: value or "" for key, value in row.items()} for row in rows]
    sql = serialize_export(results, "sql").decode()
    assert sql.count('INSERT INTO "reconciliation"') == 1
    assert 'CREATE TABLE "reconciliation" (\n    "status" VARCHAR(65535)' in sql
    assert ') VALUES\n    (' in sql
    with sqlite3.connect(":memory:") as connection:
        connection.executescript(sql)
        sql_rows = connection.execute('SELECT * FROM "reconciliation"').fetchall()
    assert sql_rows == [tuple(row[column] for column in columns) for row in rows]


def test_export_sql_sans_operations() -> None:
    """Un résultat vide crée la table sans instruction d'insertion."""
    results = RunResults.model_validate({ # pylint: disable=W0621
        "decisions": [],
        "matches": 0,
        "ambiguous": 0,
        "unmatched_left": [],
        "unmatched_right": [],
    })
    sql = serialize_export(results, "sql").decode()
    assert "INSERT INTO" not in sql
    with sqlite3.connect(":memory:") as connection:
        connection.executescript(sql)
        assert connection.execute('SELECT * FROM "reconciliation"').fetchall() == []


@pytest.mark.parametrize("format_file", ["csv", "json", "sql"])
def test_output_retourne_un_export(
    results: RunResults, # pylint: disable=W0621
    monkeypatch: pytest.MonkeyPatch,
    format_file: str,
) -> None:
    """Le service répond directement avec le contenu demandé."""
    monkeypatch.setattr(
        RunRepository,
        "get",
        Mock(return_value=SimpleNamespace(
            status="completed",
            results=results.model_dump(mode="json"),
        )),
    )
    monkeypatch.setattr(RunRepository, "results", Mock(return_value=results))
    with TestClient(get_app()) as client:
        response = client.get(
            f"/output/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/export?format={format_file}",
            headers={"Authorization": "Bearer jeton-de-test"},
        )
    assert response.status_code == 200
    assert response.content == serialize_export(results, format_file)


@pytest.mark.parametrize("run_status", ["pending", "running", "failed"])
def test_run_non_termine_refuse_le_telechargement(
    monkeypatch: pytest.MonkeyPatch, run_status: str,
) -> None:
    """Un run non terminé ne fournit aucun contenu."""
    monkeypatch.setattr(
        RunRepository, "get", Mock(return_value=SimpleNamespace(status=run_status))
    )
    with TestClient(get_app()) as client:
        response = client.get(
            "/output/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/export?format=csv",
            headers={"Authorization": "Bearer jeton-de-test"},
        )
    assert response.status_code == 409
    assert response.json()["detail"]["status"] == run_status


def test_limite_100_mio_et_force(
    results: RunResults, # pylint: disable=W0621
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La limite est appliquée sauf avec le forçage explicite."""
    monkeypatch.setattr(
        RunRepository,
        "get",
        Mock(return_value=SimpleNamespace(
            status="completed",
            results=results.model_dump(mode="json"),
        )),
    )
    monkeypatch.setattr(RunRepository, "results", Mock(return_value=results))
    monkeypatch.setattr("api_output.output.MAX_CONTENT_LENGTH", 4)
    with TestClient(get_app()) as client:
        refused = client.get(
            "/output/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/export?format=csv",
            headers={"Authorization": "Bearer jeton-de-test"},
        )
        accepted = client.get(
            "/output/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/export?format=csv&force=true",
            headers={"Authorization": "Bearer jeton-de-test"},
        )
    assert refused.status_code == 413
    assert accepted.status_code == 200


def test_ancien_resultat_est_refuse(results: RunResults) -> None: # pylint: disable=W0621
    """Un export incomplet ne masque pas l'absence de données historiques."""
    results.unmatched_left = None
    with pytest.raises(ExportError, match="ancien"):
        serialize_export(results, "csv")
