"""Vérifie le téléchargement des exports depuis le service Output."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
from typer.testing import CliRunner

from concordia.cli import app
from concordia.commands import _common
from concordia.commands import run as run_commands

runner = CliRunner()
TOKEN = "jeton-de-test"
RUN_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


def _configure(monkeypatch: pytest.MonkeyPatch) -> None:
    config = {
        "addresses": {"core": "127.0.0.1", "output": "127.0.0.1"},
        "ports": {"output": 39271},
    }
    monkeypatch.setattr(_common, "get_token", Mock(return_value=TOKEN))
    monkeypatch.setattr(_common, "load_config", lambda: config)


@pytest.mark.parametrize("format_file", ["csv", "json", "sql"])
def test_run_export_telecharge_le_format(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, format_file: str,
) -> None:
    """La CLI appelle le service Output et écrit le contenu sans erreur."""
    _configure(monkeypatch)
    target = tmp_path / f"sortie.{format_file}"
    response = Mock(spec=requests.Response)
    response.content = b"contenu-export"
    send = Mock(return_value=response)
    monkeypatch.setattr(run_commands, "send_request", send)

    result = runner.invoke(
        app,
        [
            "run", "export", RUN_ID, f"--{format_file}",
            "--output", str(target), "--force",
        ],
    )

    assert result.exit_code == 0, result.output
    assert target.read_bytes() == b"contenu-export"
    method, url, token, payload = send.call_args.args
    assert (method, url, token, payload) == (
        "GET",
        f"http://127.0.0.1:39271/output/{RUN_ID}/export?format={format_file}&force=true",
        TOKEN,
        None,
    )


def test_run_export_refuse_ecrasement(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """La commande ne remplace jamais un fichier existant."""
    _configure(monkeypatch)
    target = tmp_path / "sortie.csv"
    target.write_bytes(b"original")

    result = runner.invoke(
        app,
        ["run", "export", RUN_ID, "--csv", "--output", str(target)],
    )

    assert result.exit_code != 0
    assert target.read_bytes() == b"original"


@pytest.mark.parametrize("status", [400, 409, 413, 422, 500])
def test_run_export_affiche_une_erreur_http(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: int,
) -> None:
    """Une réponse HTTP détaillée n'écrit aucun fichier."""
    _configure(monkeypatch)
    target = tmp_path / "sortie.csv"
    response = Mock()
    response.status_code = status
    response.json.return_value = {"detail": "Erreur test"}
    error = requests.HTTPError(response=response)
    monkeypatch.setattr(run_commands, "send_request", Mock(side_effect=error))

    result = runner.invoke(
        app,
        ["run", "export", RUN_ID, "--csv", "--output", str(target)],
    )

    assert result.exit_code != 0
    assert not target.exists()
