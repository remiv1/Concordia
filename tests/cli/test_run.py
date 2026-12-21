"""Vérifie le contrat entre les commandes de run et le service Core."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
from typer.testing import CliRunner

from concordia.cli import app
from concordia.commands import _common

runner = CliRunner()
RUN_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
LEFT_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
RIGHT_ID = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
BASE_URL = "http://127.0.0.1:39000"
RESULT = {"matches": 1, "ambiguous": 0, "decisions": [{"score": "85.00"}]}


@pytest.fixture(name="request_mock")
def request_mock_fixture(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Intercepte les échanges HTTP après injection de la configuration locale."""
    monkeypatch.setattr(_common, "get_token", Mock(return_value="jeton-de-test"))
    monkeypatch.setattr(
        _common, "load_config",
        lambda: {"addresses": {"core": "127.0.0.1"}, "ports": {"core": 39000}},
    )
    request = Mock()
    monkeypatch.setattr(requests, "request", request)
    return request


def _respond(request: Mock, status_code: int, data: object) -> None:
    response = Mock(spec=requests.Response, status_code=status_code)
    response.json.return_value = data
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
    request.return_value = response


@pytest.mark.parametrize("version", [None, "1.0.0"])
def test_run_start_affiche_seulement_l_identifiant(
    request_mock: Mock, version: str | None,
) -> None:
    """Conserve l'ordre de la paire et transmet la version seulement si demandée."""
    _respond(request_mock, 202, {"id": RUN_ID, "status": "pending"})
    options = ["--model-version", version] if version is not None else []

    result = runner.invoke(app, ["run", "start", "colis", f"{LEFT_ID},{RIGHT_ID}", *options])

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{RUN_ID}\n"
    payload = {"model_id": "colis", "left_bronze_id": LEFT_ID, "right_bronze_id": RIGHT_ID}
    if version is not None:
        payload["model_version"] = version
    request_mock.assert_called_once_with(
        "POST", f"{BASE_URL}/run", json=payload,
        headers={"Authorization": "Bearer jeton-de-test"}, timeout=30,
    )


def test_run_start_transmet_force(request_mock: Mock) -> None:
    """Transmet explicitement le forçage sans modifier la sortie standard."""
    _respond(request_mock, 202, {"id": RUN_ID, "status": "pending"})

    result = runner.invoke(app, ["run", "start", "colis", f"{LEFT_ID},{RIGHT_ID}", "--force"])

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{RUN_ID}\n"
    assert request_mock.call_args.kwargs["json"] == {
        "model_id": "colis", "left_bronze_id": LEFT_ID, "right_bronze_id": RIGHT_ID,
        "force": True,
    }


@pytest.mark.parametrize("data", [LEFT_ID, f"{LEFT_ID},invalide", f"{LEFT_ID},{RIGHT_ID},{RUN_ID}"])
def test_run_start_refuse_une_paire_mal_formee(request_mock: Mock, data: str) -> None:
    """Une paire incomplète ou invalide ne déclenche aucune requête."""
    result = runner.invoke(app, ["run", "start", "colis", data])

    assert result.exit_code != 0
    assert "GAUCHE,DROITE" in result.stderr
    request_mock.assert_not_called()


def test_run_status_conserve_le_motif_d_echec(request_mock: Mock) -> None:
    """Un échec de rapprochement est visible dans le JSON du statut."""
    data = {
        "id": RUN_ID, "status": "failed",
        "error": {"code": "interrupted", "message": "Le worker a été interrompu."},
    }
    _respond(request_mock, 200, data)

    result = runner.invoke(app, ["run", "status", RUN_ID])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == data
    assert request_mock.call_args.args == ("GET", f"{BASE_URL}/run/{RUN_ID}")


def test_run_ls_affiche_la_page_filtre(request_mock: Mock) -> None:
    """Liste les runs avec pagination et filtre de statut."""
    page = {
        "items": [{"id": RUN_ID, "status": "pending"}],
        "total": 1,
        "limit": 10,
        "offset": 5,
    }
    _respond(request_mock, 200, page)

    result = runner.invoke(app, [
        "run", "ls", "--limit", "10", "--offset", "5", "--status", "pending",
    ])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == page
    assert request_mock.call_args.args == (
        "GET", f"{BASE_URL}/run?limit=10&offset=5&status=pending",
    )


@pytest.mark.parametrize(("command", "endpoint"), [
    ("cancel", "cancel"),
    ("retry", "retry"),
])
def test_run_actions_retorquent_le_statut(
    request_mock: Mock, command: str, endpoint: str,
) -> None:
    """Annule ou relance un run via sa route dédiée."""
    data = {"id": RUN_ID, "status": "failed", "error": None}
    _respond(request_mock, 200, data)

    result = runner.invoke(app, ["run", command, RUN_ID])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["id"] == RUN_ID
    assert request_mock.call_args.args == ("POST", f"{BASE_URL}/run/{RUN_ID}/{endpoint}")


@pytest.mark.parametrize("export", [False, True])
def test_run_audit_affiche_ou_enregistre_le_json(
    request_mock: Mock, tmp_path: Path, export: bool,
) -> None:
    """Affiche ou écrit l'audit d'un jeu Bronze."""
    audit: dict[str, object] = {
        "bronze_id": LEFT_ID,
        "side": "left",
        "audits": [{"silver_id": RUN_ID, "matches_silver": True, "rows": []}],
    }
    _respond(request_mock, 200, audit)
    target = tmp_path / "audit.json"
    options = ["--output", str(target)] if export else []

    result = runner.invoke(app, ["run", "audit", LEFT_ID, *options])

    assert result.exit_code == 0, result.output
    assert request_mock.call_args.args == (
        "GET", f"{BASE_URL}/run/bronze/{LEFT_ID}/audit",
    )
    if export:
        assert result.stdout == ""
        assert json.loads(target.read_text(encoding="utf-8")) == audit
    else:
        assert json.loads(result.stdout) == audit


@pytest.mark.parametrize("export", [False, True])
def test_run_results_conserve_le_json(
    request_mock: Mock, tmp_path: Path, export: bool
) -> None:
    """Retourne les résultats en JSON sur stdout ou dans un nouveau fichier."""
    _respond(request_mock, 200, RESULT)
    target = tmp_path / "result.json"
    options = ["--output", str(target)] if export else []

    result = runner.invoke(app, ["run", "results", RUN_ID, *options])

    assert result.exit_code == 0, result.output
    assert request_mock.call_args.args == ("GET", f"{BASE_URL}/run/{RUN_ID}/results")
    if export:
        assert result.stdout == ""
        assert json.loads(target.read_text(encoding="utf-8")) == RESULT
        target.write_text("original", encoding="utf-8")
        repeated = runner.invoke(app, ["run", "results", RUN_ID, *options])
        assert repeated.exit_code != 0
        assert target.read_text(encoding="utf-8") == "original"
    else:
        assert json.loads(result.stdout) == RESULT


@pytest.mark.parametrize("exists", [False, True])
def test_run_non_termine_ne_touche_pas_au_fichier(
    request_mock: Mock, tmp_path: Path, exists: bool,
) -> None:
    """Un conflit HTTP ne crée ni ne remplace le fichier de destination."""
    _respond(request_mock, 409, {"detail": {"code": "run_not_completed", "status": "running"}})
    target = tmp_path / "result.json"
    if exists:
        target.write_text("original", encoding="utf-8")

    result = runner.invoke(app, ["run", "results", RUN_ID, "--output", str(target)])

    assert result.exit_code != 0
    assert result.stdout == ""
    assert "running" in result.stderr
    if exists:
        assert target.read_text(encoding="utf-8") == "original"
    else:
        assert not target.exists()
