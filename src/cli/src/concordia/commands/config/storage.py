"""Gestion du stockage pour la CLI Concordia.

.. functions::
    - `load_config`: Charge la configuration enregistrée ou ses valeurs par défaut.
    - `save_config`: Enregistre la configuration fournie.
    - `reset_config`: Restaure les valeurs par défaut de la configuration.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from pathlib import Path
import json
import os
import subprocess
import sys
from typing import Any, cast

from platformdirs import user_config_dir

CONFIG_DIR = Path(user_config_dir("concordia-cli", "Concordia"))
CONFIG_FILE = CONFIG_DIR / "config.json"
DEFAULT_CONFIG_FILE = Path(__file__).with_name("default.json")


def _original_user() -> str | None:
    geteuid = getattr(os, "geteuid", None)
    if geteuid is None or geteuid() != 0:
        return None
    return os.environ.get("CONCORDIA_ORIGINAL_UID")


def _user_config_request(action: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    original_uid = _original_user()
    home = os.environ.get("CONCORDIA_ORIGINAL_HOME")
    if not original_uid or not original_uid.isdecimal() or not home:
        raise RuntimeError("Le contexte de l'utilisateur d'origine est invalide.")
    env = os.environ.copy()
    env.pop("CONCORDIA_ORIGINAL_UID", None)
    env["HOME"] = home
    config_home = env.pop("CONCORDIA_XDG_CONFIG_HOME", None)
    env.pop("XDG_CONFIG_HOME", None)
    if config_home is not None:
        env["XDG_CONFIG_HOME"] = config_home
    if sys.platform == "darwin":
        command = ["sudo", "-A", "-u", f"#{original_uid}", "--"]
    else:
        import pwd  # pylint: disable=import-outside-toplevel

        try:
            username = pwd.getpwuid(int(original_uid)).pw_name
        except KeyError as error:
            raise RuntimeError("L'utilisateur d'origine est introuvable.") from error
        command = ["runuser", "--preserve-environment", "-u", username, "--"]
    command.extend(["env", "-u", "XDG_CONFIG_HOME", f"HOME={home}"])
    if config_home is not None:
        command.append(f"XDG_CONFIG_HOME={config_home}")
    command.extend([sys.executable, "-m", "concordia.commands.config.storage_helper"])
    result = subprocess.run(
        command,
        input=json.dumps({"action": action, "config": config}),
        text=True,
        capture_output=True,
        check=False,
        env=env,
    )
    if result.returncode:
        raise RuntimeError(
            result.stderr.strip() or "Impossible d'accéder à la configuration utilisateur."
        )
    response: object = json.loads(result.stdout)
    if not isinstance(response, dict):
        raise RuntimeError("Réponse invalide du gestionnaire de configuration.")
    return cast(dict[str, Any], response)


def load_config() -> dict[str, Any]:
    """Charge la configuration par défaut et les éventuels réglages enregistrés."""
    if _original_user() is not None:
        return _user_config_request("load")
    config = json.loads(DEFAULT_CONFIG_FILE.read_text(encoding="utf-8"))

    if CONFIG_FILE.exists():
        saved_config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        for section in ("addresses", "ports"):
            config[section].update(saved_config.get(section, {}))

    return config

def save_config(config: dict[str, Any]) -> None:
    """Enregistre la configuration locale."""
    if _original_user() is not None:
        _user_config_request("save", config)
        return
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(config, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def reset_config() -> None:
    """Réinitialise la configuration locale aux valeurs par défaut."""
    config = json.loads(DEFAULT_CONFIG_FILE.read_text(encoding="utf-8"))
    save_config(config)
