"""Gestion de la configuration pour la CLI Concordia."""
from __future__ import annotations

import typer

from .cli import config_cli_app
from .elevation import elevate

config_app = typer.Typer(
    no_args_is_help=True,
    help="Commande de configuration pour la CLI Concordia"
)

@config_app.callback()
def elevate_config() -> None:
    """Exige les privilèges avant toute commande de configuration."""
    elevate()

config_app.add_typer(config_cli_app, name="cli")
