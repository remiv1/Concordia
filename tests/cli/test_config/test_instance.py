"""Tests d'intégration contre une instance Concordia conteneurisée.""" # pylint: disable=R0801
from __future__ import annotations

import json
import os
import secrets
from typing import Any

import keyring
import pytest
from typer.testing import CliRunner

from concordia.cli import app
from concordia.commands import config as config_commands
from concordia.commands.config.cli.token import get_token, set_token
from concordia.commands.config.storage import load_config, save_config

pytestmark = pytest.mark.integration
runner = CliRunner()


@pytest.fixture
def instance_config() -> dict[str, Any]:
    """Persiste la configuration de l'instance dans le XDG temporaire."""
    config = load_config()
    config["addresses"]["core"] = "127.0.0.1"
    save_config(config)
    return load_config()


def test_health_cli_reaches_all_real_services(
    instance_config: dict[str, Any], # pylint: disable=W0621
) -> None:
    """Vérifie les cinq endpoints réels via la commande CLI principale."""
    service_names = ("core", "input", "output", "ia", "config")
    mapped_ports = tuple(
        int(port)
        for port in os.environ["CONCORDIA_INSTANCE_PORTS"].split(",")
    )
    assert instance_config["ports"] == dict(
        zip(service_names, mapped_ports, strict=True)
    )

    result = runner.invoke(app, ["health"])

    assert result.exit_code == 0, result.output
    for service in ("Core", "Input", "Output", "IA", "Config"):
        assert service in result.output
    assert result.output.count("OK") == 5


def test_config_show_uses_the_isolated_xdg_file(
    monkeypatch: pytest.MonkeyPatch,
    instance_config: dict[str, Any], # pylint: disable=W0621
) -> None:
    """Vérifie la config persistée via la vraie commande sans élévation."""
    def skip_privilege_escalation() -> None:
        return None

    monkeypatch.setattr(config_commands, "elevate", skip_privilege_escalation)

    result = runner.invoke(app, ["config", "cli", "show", "--json"])

    assert result.exit_code == 0, result.output
    output = json.loads(result.output)
    assert output["addresses"] == instance_config["addresses"]
    assert output["ports"] == instance_config["ports"]


def test_keyring_round_trip_uses_a_temporary_service_namespace() -> None:
    """Vérifie un aller-retour Keyring sans modifier le service utilisateur."""
    service = os.environ["CONCORDIA_KEYRING_SERVICE"]
    assert service != "concordia-cli"
    assert keyring.get_password(service, "stdr") is None

    secret = secrets.token_urlsafe(32)
    try:
        set_token(secret, token_id="stdr")
        assert get_token("stdr") == secret
    finally:
        if keyring.get_password(service, "stdr") == secret:
            keyring.delete_password(service, "stdr")
