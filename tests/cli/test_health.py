"""Tests des commandes de santé de la CLI Concordia."""
from __future__ import annotations

import json
from unittest.mock import Mock

import pytest
import requests
from typer.testing import CliRunner

from concordia.commands import health as health_commands

runner = CliRunner()


@pytest.mark.parametrize(
    ("arguments", "expected_services"),
    [
        ([], ["IA", "Config", "Core", "Input", "Output"]),
        (["--ai", "--input"], ["IA", "Input"]),
        (["--core"], ["Core"]),
    ],
)
def test_health_checks_selected_services(
    monkeypatch: pytest.MonkeyPatch,
    arguments: list[str],
    expected_services: list[str],
) -> None:
    """Teste que seuls les services sélectionnés sont vérifiés."""
    calls: list[tuple[str, str, int]] = []

    def fake_load_config() -> dict[str, dict[str, str | int]]:
        return {
            "addresses": {"core": "127.0.0.9"},
            "ports": {
                "core": 39000,
                "input": 39270,
                "output": 39271,
                "ia": 39272,
                "config": 39273,
            },
        }

    def fake_check_health(
        service: str,
        address: str,
        port: int,
    ) -> tuple[str, str, str]:
        calls.append((service, address, port))
        return service, "OK", "Service opérationnel"

    monkeypatch.setattr(health_commands, "load_config", fake_load_config)
    monkeypatch.setattr(health_commands, "check_health", fake_check_health)

    result = runner.invoke(health_commands.health_app, arguments)

    assert result.exit_code == 0, result.output
    port_by_service = {
        "IA": 39272,
        "Config": 39273,
        "Core": 39000,
        "Input": 39270,
        "Output": 39271,
    }
    assert calls == [
        (service, "127.0.0.9", port_by_service[service])
        for service in expected_services
    ]
    for service in expected_services:
        assert service in result.output


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (200, ("IA", "OK", "Service opérationnel")),
        (503, ("IA", "Erreur", "Code de statut: 503")),
    ],
)
def test_check_health_reports_http_status(
    monkeypatch: pytest.MonkeyPatch,
    status_code: int,
    expected: tuple[str, str, str],
) -> None:
    """Teste le rendu des réponses HTTP réussies et en erreur."""
    def fake_get(url: str, **_kwargs: object) -> requests.Response:
        assert url == "http://127.0.0.1:39272/health"
        response = requests.Response()
        response.status_code = status_code
        return response

    monkeypatch.setattr(health_commands.requests, "get", fake_get)

    assert health_commands.check_health("IA", "127.0.0.1", 39272) == expected


@pytest.mark.parametrize(
    ("exception", "expected_details"),
    [
        (
            requests.ConnectionError("détail réseau verbeux"),
            "Instance injoignable sur 127.0.0.1:39272. "
            "Vérifiez qu'elle est démarrée et accessible.",
        ),
        (
            requests.Timeout("délai réseau"),
            "Délai dépassé en contactant l'instance sur 127.0.0.1:39272.",
        ),
        (
            requests.RequestException("détail interne"),
            "Échec de la requête health vers 127.0.0.1:39272.",
        ),
    ],
)
def test_check_health_reports_clear_request_errors(
    monkeypatch: pytest.MonkeyPatch,
    exception: requests.RequestException,
    expected_details: str,
) -> None:
    """Teste des messages concis selon le type d'erreur HTTP."""
    def raise_connection_error(url: str, **_kwargs: object) -> None:
        assert url == "http://127.0.0.1:39272/health"
        raise exception

    monkeypatch.setattr(health_commands.requests, "get", raise_connection_error)

    assert health_commands.check_health("IA", "127.0.0.1", 39272) == (
        "IA",
        "Erreur",
        expected_details,
    )


def test_health_json_preserves_external_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """Produit du JSON valide sans interpréter ou couper les valeurs externes."""
    address = "[red]" + "a" * 100 + "[/red]"

    def fake_load_config() -> dict[str, dict[str, str | int]]:
        return {
            "addresses": {"core": address},
            "ports": {"ia": 1, "config": 2, "core": 3, "input": 4, "output": 5},
        }

    monkeypatch.setattr(health_commands, "load_config", fake_load_config)

    monkeypatch.setattr(health_commands.requests, "get", Mock(side_effect=requests.Timeout()))
    result = runner.invoke(health_commands.health_app, ["--json"])
    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    data = json.loads(result.stdout)
    assert set(data) == {"IA", "Config", "Core", "Input", "Output"}
    assert data["Core"] == [
        "Core", "Erreur", f"Délai dépassé en contactant l'instance sur {address}:3."
    ]
