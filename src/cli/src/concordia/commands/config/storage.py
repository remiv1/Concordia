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
from typing import Any

from platformdirs import user_config_dir

CONFIG_DIR = Path(user_config_dir("concordia-cli", "Concordia"))
CONFIG_FILE = CONFIG_DIR / "config.json"
DEFAULT_CONFIG_FILE = Path(__file__).with_name("default.json")

def load_config() -> dict[str, Any]:
    """Charge la configuration par défaut et les éventuels réglages enregistrés."""
    config = json.loads(DEFAULT_CONFIG_FILE.read_text(encoding="utf-8"))

    if CONFIG_FILE.exists():
        saved_config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        for section in ("addresses", "ports"):
            config[section].update(saved_config.get(section, {}))

    return config

def save_config(config: dict[str, Any]) -> None:
    """Enregistre la configuration locale."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(config, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def reset_config() -> None:
    """Réinitialise la configuration locale aux valeurs par défaut."""
    config = json.loads(DEFAULT_CONFIG_FILE.read_text(encoding="utf-8"))
    save_config(config)
