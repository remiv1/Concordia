"""Tests des commandes de configuration de la CLI Concordia."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any, cast
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from concordia.commands.config.cli import show as show_commands
from concordia.commands.config.cli import token as token_commands
from concordia.commands.config.cli import erase as erase_commands
from concordia.commands.config.cli import address as address_commands
from concordia.commands.config.cli import ports as ports_commands
from concordia.commands.config import storage as storage_commands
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

    def fake_get_token(token_id: TokenID) -> str | None: # pylint: disable=R1711
        if token_id == "stdr":
            raise show_commands.KeyringAccessError("backend indisponible")
        return None

    monkeypatch.setattr(show_commands, "load_config", fake_load_config)
    monkeypatch.setattr(show_commands, "get_token", fake_get_token)

    result = runner.invoke(show_commands.show_app, ["--json"])

    assert result.exit_code == 0, result.output
    output = cast(dict[str, Any], json.loads(result.output))
    assert output["tokens"] == {"stdr": "INDISPONIBLE", "cnfg": "NOT SET"}


def test_erase_restores_config_and_deletes_both_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Teste le reset et la suppression de chaque token avec --yes."""
    calls: list[str] = []

    def fake_delete_token(token_id: TokenID) -> None:
        calls.append(token_id)

    monkeypatch.setattr(
        erase_commands,
        "reset_config",
        lambda: calls.append("reset"),
    )
    monkeypatch.setattr(erase_commands, "delete_token", fake_delete_token)

    result = runner.invoke(erase_commands.erase_app, ["--yes"])

    assert result.exit_code == 0, result.output
    assert calls == ["reset", "stdr", "cnfg"]


def test_erase_reports_keyring_failure_after_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Teste que le reset a lieu même si un token ne peut être supprimé."""
    calls: list[str] = []

    def fake_delete_token(token_id: TokenID) -> None:
        calls.append(token_id)
        if token_id == "cnfg":
            raise token_commands.KeyringAccessError("backend indisponible")

    monkeypatch.setattr(
        erase_commands,
        "reset_config",
        lambda: calls.append("reset"),
    )
    monkeypatch.setattr(erase_commands, "delete_token", fake_delete_token)

    result = runner.invoke(erase_commands.erase_app, ["--yes"])

    assert result.exit_code == 1
    assert calls == ["reset", "stdr", "cnfg"]
    assert result.stdout == ""
    assert "cnfg" in result.stderr


def test_show_preserves_markup_in_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Conserve les adresses contenant des crochets en JSON et en tableau."""
    address = "[red]serveur[/red]"

    def fake_load_config() -> dict[str, Any]:
        return {"addresses": {"core": address}, "ports": {}}

    monkeypatch.setattr(show_commands, "load_config", fake_load_config)
    monkeypatch.setattr(show_commands, "get_token", Mock(return_value=None))

    json_result = runner.invoke(show_commands.show_app, ["--json"])
    assert json_result.exit_code == 0, json_result.output
    assert json.loads(json_result.stdout)["addresses"]["core"] == address
    assert json_result.stderr == ""

    table_result = runner.invoke(show_commands.show_app)
    assert table_result.exit_code == 0, table_result.output
    assert address in table_result.stdout


def test_erase_can_be_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Teste qu'une confirmation négative ne modifie rien."""
    calls: list[str] = []
    monkeypatch.setattr(
        erase_commands,
        "reset_config",
        lambda: calls.append("reset"),
    )

    result = runner.invoke(erase_commands.erase_app, input="n\n")

    assert result.exit_code != 0
    assert not calls


def test_reset_config_overwrites_saved_values_with_defaults(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Teste que le fichier local est remplacé par la configuration par défaut."""
    config_file = tmp_path / "config.json"
    config_file.write_text(
        json.dumps({"addresses": {"core": "custom"}, "ports": {"core": 1}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(storage_commands, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(storage_commands, "CONFIG_FILE", config_file)

    storage_commands.reset_config()

    defaults = json.loads(storage_commands.DEFAULT_CONFIG_FILE.read_text(encoding="utf-8"))
    saved = json.loads(config_file.read_text(encoding="utf-8"))
    assert saved == defaults


def test_address_updates_only_provided_values(monkeypatch: pytest.MonkeyPatch) -> None:
    """Teste le nettoyage et la préservation des adresses omises."""
    config: dict[str, Any] = {
        "addresses": {"core": "old-core", "cli": "old-cli"},
        "ports": {},
    }
    saved: list[dict[str, Any]] = []

    monkeypatch.setattr(address_commands, "load_config", lambda: config)
    monkeypatch.setattr(address_commands, "save_config", saved.append)

    result = runner.invoke(address_commands.address_app, ["--core", "  new-core  "])

    assert result.exit_code == 0, result.output
    assert saved[0]["addresses"] == {"core": "new-core", "cli": "old-cli"}


def test_address_rejects_empty_value(monkeypatch: pytest.MonkeyPatch) -> None:
    """Teste le refus d'une adresse vide après suppression des espaces."""
    saved: list[dict[str, Any]] = []

    def fake_load_config() -> dict[str, Any]:
        return {"addresses": {}, "ports": {}}

    monkeypatch.setattr(
        address_commands,
        "load_config",
        fake_load_config,
    )
    monkeypatch.setattr(address_commands, "save_config", saved.append)

    result = runner.invoke(address_commands.address_app, ["--core", "  "])

    assert result.exit_code != 0
    assert not saved


def test_ports_updates_only_provided_values(monkeypatch: pytest.MonkeyPatch) -> None:
    """Teste le changement sélectif des ports."""
    config: dict[str, Any] = {
        "addresses": {},
        "ports": {
            "core": 39000,
            "input": 39270,
            "output": 39271,
            "ia": 39272,
            "config": 39273,
        },
    }
    saved: list[dict[str, Any]] = []

    monkeypatch.setattr(ports_commands, "load_config", lambda: config)
    monkeypatch.setattr(ports_commands, "save_config", saved.append)

    result = runner.invoke(
        ports_commands.ports_app,
        ["--core", "50000", "--input", "65535"],
    )

    assert result.exit_code == 0, result.output
    assert saved[0]["ports"] == {
        "core": 50000,
        "input": 65535,
        "output": 39271,
        "ia": 39272,
        "config": 39273,
    }


@pytest.mark.parametrize("port", ["0", "65536"])
def test_ports_rejects_values_out_of_range(
    monkeypatch: pytest.MonkeyPatch,
    port: str,
) -> None:
    """Teste le rejet des ports hors de la plage TCP/UDP valide."""
    saved: list[dict[str, Any]] = []

    def fake_load_config() -> dict[str, Any]:
        return {"addresses": {}, "ports": {}}

    monkeypatch.setattr(
        ports_commands,
        "load_config",
        fake_load_config,
    )
    monkeypatch.setattr(ports_commands, "save_config", saved.append)

    result = runner.invoke(ports_commands.ports_app, ["--core", port])

    assert result.exit_code != 0
    assert not saved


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


@pytest.mark.parametrize("token_id", ["stdr", "cnfg"])
def test_keyring_helper_deletes_token(
    monkeypatch: pytest.MonkeyPatch,
    token_id: str,
) -> None:
    """Teste la suppression du token ciblé dans le trousseau."""
    service = "concordia-cli-integration-test"
    deleted: list[tuple[str, str]] = []

    def fake_delete_password(service: str, username: str) -> None:
        deleted.append((service, username))

    monkeypatch.setattr(
        "concordia.commands.config.keyring_helper.keyring.delete_password",
        fake_delete_password,
    )
    monkeypatch.setenv("CONCORDIA_KEYRING_SERVICE", service)
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"action": "delete", "token_id": token_id})),
    )
    output = io.StringIO()
    monkeypatch.setattr(sys, "stdout", output)

    keyring_helper_main()

    assert deleted == [(service, token_id)]
    assert json.loads(output.getvalue()) == {"ok": True}
