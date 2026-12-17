"""Tests des commandes de soumission input de la CLI."""
from __future__ import annotations

from base64 import b64encode
import hashlib
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
import requests
from typer.testing import CliRunner

from concordia.cli import app
from concordia.commands import _common
from concordia.commands import ports as ports_commands

runner = CliRunner()
FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
INPUT_ID = "550e8400-e29b-41d4-a716-446655440000"


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize(
    ("filename", "format_file", "format_options"),
    [
        ("input.json", "json", ("--json",)),
        ("input.csv", "csv", ("--csv",)),
        ("input.xlsx", "xlsx", ("--xlsx",)),
    ],
)
def test_input_command_posts_encoded_file_and_prints_id(
    monkeypatch: pytest.MonkeyPatch,
    side: str,
    filename: str,
    format_file: str,
    format_options: tuple[str, ...],
) -> None:
    """Vérifie l'appel HTTP, les métadonnées et l'identifiant affiché."""
    file_path = FIXTURES_DIR / filename
    file_data = file_path.read_bytes()
    requests_made: list[tuple[str, dict[str, Any], dict[str, str], int]] = []

    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {
            "addresses": {"core": "127.0.0.9"},
            "ports": {"input": 49270},
        },
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value="standard-token"),
    )

    def fake_post(
        method: str,
        url: str,
        *,
        json: dict[str, Any],
        headers: dict[str, str],
        timeout: int,
    ) -> Mock:
        assert method == "POST"
        requests_made.append((url, json, headers, timeout))
        response = Mock(spec=requests.Response)
        response.raise_for_status.return_value = None
        response.json.return_value = {"id": INPUT_ID}
        return response

    monkeypatch.setattr(ports_commands.requests, "request", fake_post)

    result = runner.invoke(
        app,
        ["ports", "input", side, str(file_path), *format_options],
    )

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{INPUT_ID}\n"
    assert result.stderr == ""
    assert requests_made == [
        (
            "http://127.0.0.9:49270/input/submit",
            {
                "metadata": {
                    "side": side,
                    "format_file": format_file,
                    "source_sha256": hashlib.sha256(file_data).hexdigest(),
                },
                "data": b64encode(file_data).decode("ascii"),
            },
            {"Authorization": "Bearer standard-token"},
            30,
        )
    ]


def test_input_command_rejects_missing_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie qu'aucune requête n'est envoyée sans token standard."""
    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {"addresses": {"core": "127.0.0.1"}, "ports": {"input": 39270}},
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value=None),
    )
    monkeypatch.setattr(
        ports_commands.requests,
        "request",
        Mock(side_effect=AssertionError("Aucune requête ne doit être envoyée.")),
    )

    result = runner.invoke(
        app,
        [
            "ports",
            "input",
            "left",
            str(FIXTURES_DIR / "input.json"),
            "--json",
        ],
    )

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "token standard" in result.stderr


def test_input_command_rejects_multiple_format_options() -> None:
    """Vérifie que deux formats explicites ne peuvent pas être combinés."""
    result = runner.invoke(
        app,
        [
            "ports",
            "input",
            "left",
            str(FIXTURES_DIR / "input.json"),
            "--json",
            "--csv",
        ],
    )

    assert result.exit_code != 0
    assert "une seule option de format" in result.output


def test_input_command_requires_explicit_format() -> None:
    """Vérifie que l'extension ne sert pas à déterminer le format."""
    result = runner.invoke(
        app,
        ["ports", "input", "left", str(FIXTURES_DIR / "input.json")],
    )

    assert result.exit_code != 0
    assert "une seule option de format" in result.output


def test_input_command_accepts_extensionless_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Vérifie qu'un fichier sans extension est accepté avec un format explicite."""
    file_path = tmp_path / "input-data"
    file_data = (FIXTURES_DIR / "input.json").read_bytes()
    file_path.write_bytes(file_data)
    request_payloads: list[dict[str, Any]] = []

    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {"addresses": {"core": "127.0.0.1"}, "ports": {"input": 39270}},
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value="standard-token"),
    )

    def fake_post(*_args: object, **kwargs: Any) -> Mock:
        request_payloads.append(kwargs["json"])
        response = Mock(spec=requests.Response)
        response.raise_for_status.return_value = None
        response.json.return_value = {"id": INPUT_ID}
        return response

    monkeypatch.setattr(ports_commands.requests, "request", fake_post)
    result = runner.invoke(
        app,
        ["ports", "input", "left", str(file_path), "--json"],
    )

    assert result.exit_code == 0, result.output
    assert result.output.strip() == INPUT_ID
    assert request_payloads[0]["metadata"]["format_file"] == "json"


def test_input_command_reports_http_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie qu'un statut HTTP d'erreur produit un message concis."""
    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {"addresses": {"core": "127.0.0.1"}, "ports": {"input": 39270}},
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value="standard-token"),
    )

    def fake_post(*_args: object, **_kwargs: object) -> requests.Response:
        response = requests.Response()
        response.status_code = 503
        return response

    monkeypatch.setattr(ports_commands.requests, "request", fake_post)
    result = runner.invoke(
        app,
        ["ports", "input", "left", str(FIXTURES_DIR / "input.json"), "--json"],
    )

    assert result.exit_code == 1
    assert "statut HTTP 503" in result.output
    assert "momentanément indisponible" in result.output


@pytest.mark.parametrize(
    ("status_code", "expected_message"),
    [
        (401, "Token standard invalide"),
        (403, "pas autorisé"),
        (404, "route de soumission input est introuvable"),
        (422, "rejeté le fichier ou ses métadonnées"),
        (429, "limite temporairement les soumissions"),
        (418, "Erreur HTTP non détaillée"),
    ],
)
def test_input_command_reports_specific_http_errors(
    monkeypatch: pytest.MonkeyPatch,
    status_code: int,
    expected_message: str,
) -> None:
    """Vérifie que les statuts HTTP courants disposent d'un message explicite."""
    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {"addresses": {"core": "127.0.0.1"}, "ports": {"input": 39270}},
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value="standard-token"),
    )

    def fake_post(*_args: object, **_kwargs: object) -> requests.Response:
        response = requests.Response()
        response.status_code = status_code
        return response

    monkeypatch.setattr(ports_commands.requests, "request", fake_post)
    result = runner.invoke(
        app,
        ["ports", "input", "left", str(FIXTURES_DIR / "input.json"), "--json"],
    )

    assert result.exit_code == 1
    assert f"statut HTTP {status_code}" in result.output
    assert expected_message in result.output
