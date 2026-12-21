"""Accès à la configuration sous l'identité de son propriétaire."""
from __future__ import annotations

import json
import sys
from typing import Any, cast

from .storage import load_config, save_config


def main() -> None:
    """Exécute une requête de lecture ou d'écriture sur l'entrée standard."""
    request: dict[str, Any] = json.load(sys.stdin)
    action = request.get("action")
    if action == "load":
        result = load_config()
    elif action == "save":
        config: object = request.get("config")
        if not isinstance(config, dict):
            raise ValueError("La configuration à enregistrer est invalide.")
        save_config(cast(dict[str, Any], config))
        result = {}
    else:
        raise ValueError("Action de configuration inconnue.")
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
