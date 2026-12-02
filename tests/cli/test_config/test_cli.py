"""Tests des commandes de configuration de la CLI Concordia."""
from __future__ import annotations

import io
import json
import sys
from typing import Any, cast

import pytest
from typer.testing import CliRunner

from concordia.commands.config.cli import show as show_commands
from concordia.commands.config.cli import token as token_commands
from concordia.commands.config.keyring_helper import main as keyring_helper_main
from concordia.commands.config.cli.token import TokenID

runner = CliRunner()


@pytest.mark.parametrize(
    ("stdr_value", "cnfg_value", "expected"),
    [
        ("secret-standard", "secret-config", {"stdr": "OK", "cnfg": "OK"}),
        (None, "secret-config", {"stdr": "NOT SET", "cnfg": "OK"}),
    ],
)
def test_show_json_reports_token_presence_without_values(
    monkeypatch: pytest.MonkeyPatch,
    stdr_value: str | None,
    cnfg_value: str | None,
    expected: dict[str, str],
) -> None:
    """Teste l'affichage JSON des états sans révéler les secrets."""
    def fake_load_config() -> dict[str, Any]:
        return {"addresses": {"core": "127.0.0.1"}, "ports": {"core": 39000}}

    values: dict[str, str | None] = {"stdr": stdr_value, "cnfg": cnfg_value}

    def fake_get_token(token_id: TokenID) -> str | None:
        return values[token_id]

    monkeypatch.setattr(show_commands, "load_config", fake_load_config)
    monkeypatch.setattr(show_commands, "get_token", fake_get_token)

    result = runner.invoke(show_commands.show_app, ["--json"])

    assert result.exit_code == 0, result.output
    output = cast(dict[str, Any], json.loads(result.output))
    assert output["tokens"] == expected
    assert "secret-standard" not in result.output
    assert "secret-config" not in result.output


def test_show_reports_each_token_unavailable_independently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Teste l'indisponibilité d'un token sans masquer l'état de l'autre."""
    def fake_load_config() -> dict[str, Any]:
        return {}

    def fake_get_token(token_id: TokenID) -> str | None:
        if token_id == "stdr":
            raise show_commands.KeyringAccessError("backend indisponible")
        return None

    monkeypatch.setattr(show_commands, "load_config", fake_load_config)
    monkeypatch.setattr(show_commands, "get_token", fake_get_token)

    result = runner.invoke(show_commands.show_app, ["--json"])

    assert result.exit_code == 0, result.output
    output = cast(dict[str, Any], json.loads(result.output))
    assert output["tokens"] == {"stdr": "INDISPONIBLE", "cnfg": "NOT SET"}


@pytest.mark.parametrize("token_id", ["stdr", "cnfg"])
def test_token_command_prompts_and_saves_selected_id(
    monkeypatch: pytest.MonkeyPatch,
    token_id: str,
) -> None:
    """Teste la saisie masquée et l'enregistrement de l'identifiant choisi."""
    secret = "token-test-ne-doit-pas-apparaitre"
    saved: list[tuple[str, str]] = []

    def fake_set_token(value: str, token_id: TokenID) -> None:
        saved.append((value, token_id))

    monkeypatch.setattr(token_commands, "set_token", fake_set_token)

    result = runner.invoke(
        token_commands.token_app,
        [token_id],
        input=f"{secret}\n{secret}\n",
    )

    assert result.exit_code == 0, result.output
    assert saved == [(secret, token_id)]
    assert secret not in result.output


@pytest.mark.parametrize("token_id", ["stdr", "cnfg"])
def test_keyring_helper_uses_separate_token_ids(
    monkeypatch: pytest.MonkeyPatch,
    token_id: str,
) -> None:
    """Teste le routage des identifiants distincts vers Keyring."""
    secret = f"secret-{token_id}"
    service = "concordia-cli-integration-test"
    saved: list[tuple[str, str, str]] = []

    def fake_set_password(service: str, username: str, password: str) -> None:
        saved.append((service, username, password))

    monkeypatch.setattr(
        "concordia.commands.config.keyring_helper.keyring.set_password",
        fake_set_password,
    )
    monkeypatch.setenv("CONCORDIA_KEYRING_SERVICE", service)
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"action": "set", "token_id": token_id, "token": secret})),
    )
    output = io.StringIO()
    monkeypatch.setattr(sys, "stdout", output)

    keyring_helper_main()

    assert saved == [(service, token_id, secret)]
    assert json.loads(output.getvalue()) == {"ok": True}
