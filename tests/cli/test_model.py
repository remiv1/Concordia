"""Tests des commandes CLI de gestion des modèles."""
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
import requests
import yaml
from typer.testing import CliRunner

from concordia.cli import app
from concordia.commands import _common
from concordia.commands import model as model_commands

runner = CliRunner()


@pytest.mark.parametrize(
    ("option", "filename"),
    [
        ("--yaml", "model.yml"),
        ("--json", "model.json"),
    ],
)
def test_template_formats_and_no_overwrite(tmp_path: Path, option: str, filename: str) -> None:
    """Génère le template demandé sans écraser un fichier existant."""
    result = runner.invoke(app, ["model", "template", str(tmp_path), option])
    assert result.exit_code == 0, result.output
    template = yaml.safe_load((tmp_path / filename).read_text(encoding="utf-8"))
    assert template["model"]["id"] is None
    assert template["sources"]["left"]["fields"]
    assert runner.invoke(app, ["model", "template", str(tmp_path), option]).exit_code == 1
    assert yaml.safe_load((tmp_path / filename).read_text(encoding="utf-8")) == template


@pytest.mark.parametrize(
    ("options", "endpoint", "result", "expected"),
    [
        (
            [],
            "/model",
            {"id": "model-id", "dry_run": False},
            "model-id"
        ),
        (
            ["--validate"],
            "/model/validate",
            {"valid": True},
            "Modèle valide.",
        ),
        (
            ["--dry-run"],
            "/model?dry_run=true",
            {"id": "model-id", "dry_run": True},
            "model-id",
        ),
        (
            ["--validate", "--dry-run"],
            "/model?dry_run=true",
            {"id": "model-id", "dry_run": True},
            "model-id",
        ),
    ],
)
def test_create_dispatches_modes( # pylint: disable=R0913,R0917
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    options: list[str],
    endpoint: str,
    result: dict[str, Any],
    expected: str,
) -> None:
    """Envoie le document au bon endpoint selon le mode demandé."""
    model_file = tmp_path / "model.yml"
    model_file.write_text("model:\n  created_at: 2026-12-04\n", encoding="utf-8")
    request = Mock(return_value=result)
    monkeypatch.setattr(model_commands, "_request", request)
    output = runner.invoke(app, ["model", "create", str(model_file), *options])
    assert output.exit_code == 0, output.output
    assert output.stdout.strip() == expected
    request.assert_called_once_with("POST", endpoint, {"model": {"created_at": "2026-12-04"}})


@pytest.mark.parametrize("content", ["[", "[]", "model: [", "value: .nan"])
def test_create_rejects_invalid_yaml(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    content: str,
) -> None:
    """Rejette les documents invalides avant toute requête."""
    model_file = tmp_path / "model.yml"
    model_file.write_text(content, encoding="utf-8")
    request = Mock()
    monkeypatch.setattr(model_commands, "_request", request)
    assert runner.invoke(app, ["model", "create", str(model_file)]).exit_code == 1
    request.assert_not_called()


def test_list_and_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Affiche les modèles et les erreurs HTTP renvoyées par le Core."""
    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {"addresses": {"core": "localhost"}, "ports": {"core": 39000}},
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value="token"),
    )
    response = Mock(spec=requests.Response)
    response.json.return_value = [
        {"id": "id", "name": "Nom", "version": "0.1.0", "status": "DRAFT", "archived": False}
    ]
    request = Mock(return_value=response)
    monkeypatch.setattr(model_commands.requests, "request", request)
    result = runner.invoke(app, ["model", "ls"])
    assert result.exit_code == 0, result.output
    assert "id\tNom\t0.1.0\tDRAFT" in result.output
    assert request.call_args.kwargs["headers"] == {"Authorization": "Bearer token"}
    error_response = requests.Response()
    error_response.status_code = 409
    response.raise_for_status.side_effect = requests.HTTPError(response=error_response)
    assert "409" in runner.invoke(app, ["model", "ls"]).output


def test_validate_affiche_toutes_les_erreurs_sans_donnees(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Présente les diagnostics du Core sans exposer les données transmises."""
    model_file = tmp_path / "model.yml"
    model_file.write_text("model: {name: secret}\n", encoding="utf-8")
    def service_connection(_service: str) -> tuple[str, str]:
        return "http://core", "token"

    monkeypatch.setattr(model_commands, "service_connection", service_connection)
    response = requests.Response()
    response.status_code = 422
    response._content = ( # type: ignore # pylint: disable=W0212
        b'{"detail": [{"loc": ["body", "transformations", 0, "input"], '
        b'"msg": "Champ absent", "input": {"name": "secret"}}, '
        b'{"loc": ["body", "decision_policy", "rules", 0], "msg": "Regle inconnue"}]}'
    )
    monkeypatch.setattr(
        model_commands, "send_request", Mock(side_effect=requests.HTTPError(response=response))
    )
    result = runner.invoke(app, ["model", "create", str(model_file), "--validate"])
    assert result.exit_code == 1
    assert "transformations[0].input : Champ absent" in result.output
    assert "decision_policy.rules[0] : Regle inconnue" in result.output
    assert "secret" not in result.output


def test_template_defaults_to_yaml_and_rejects_both_formats(tmp_path: Path) -> None:
    """Le format par défaut est YAML et les options sont exclusives."""
    assert runner.invoke(
        app,
        ["model", "template", str(tmp_path), "--json", "--yaml"]
    ).exit_code != 0
    assert runner.invoke(app, ["model", "template", str(tmp_path)]).exit_code == 0
    assert (tmp_path / "model.yml").exists()


def test_create_accepts_json_and_rejects_invalid_json(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Accepte JSON valide et rejette JSON invalide sans requête supplémentaire."""
    model_file = tmp_path / "model.json"
    model_file.write_text('{"model": {"id": "id"}}', encoding="utf-8")
    request = Mock(return_value={"id": "id"})
    monkeypatch.setattr(model_commands, "_request", request)
    assert runner.invoke(app, ["model", "create", str(model_file)]).exit_code == 0
    model_file.write_text('{"model":', encoding="utf-8")
    assert runner.invoke(app, ["model", "create", str(model_file)]).exit_code == 1
    request.assert_called_once()


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (requests.Timeout(), "Délai dépassé"),
        (requests.ConnectionError(), "injoignable")
    ],
)
def test_request_connection_errors(
    monkeypatch: pytest.MonkeyPatch, failure: Exception, message: str) -> None:
    """Les erreurs de connexion sont présentées sans trace Python."""
    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {"addresses": {}, "ports": {"core": 39000}},
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value="token"),
    )
    monkeypatch.setattr(
        model_commands.requests,
        "request",
        Mock(side_effect=failure),
    )
    result = runner.invoke(app, ["model", "ls"])
    assert result.exit_code == 1
    assert message in result.output


def test_missing_token_and_invalid_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rejette l'absence de token et une réponse Core mal formée."""
    monkeypatch.setattr(_common, "get_token", Mock(return_value=None))
    assert "token standard" in runner.invoke(app, ["model", "ls"]).output
    monkeypatch.setattr(model_commands, "_request", Mock(return_value={"invalid": True}))
    result = runner.invoke(app, ["model", "ls"])
    assert result.exit_code == 1
    assert "Réponse invalide" in result.output
