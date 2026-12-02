"""Gestion des ports de configuration pour la CLI Concordia."""
from __future__ import annotations

import typer

ports_app = typer.Typer(
    no_args_is_help=True,
    help="Gestion des ports de configuration pour la CLI Concordia"
)
