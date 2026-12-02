"""Affichage de la configuration pour la CLI Concordia."""
from __future__ import annotations

from typing import cast

import typer
from rich.console import Console
from rich.table import Table
import keyring.errors

from ..storage import load_config
from .token import KeyringAccessError, TokenID, get_token

show_app = typer.Typer(
    no_args_is_help=False,
    help="Affichage de la configuration pour la CLI Concordia"
)


@show_app.callback(invoke_without_command=True)
def show(json_output: bool = typer.Option(
    False,
    "--json",
    help="Affiche la configuration au format JSON",
)) -> None:
    """Affiche la configuration de la CLI Concordia sans révéler le token."""
    config = load_config()

    def token_status(token_id: TokenID) -> str:
        try:
            return "OK" if get_token(token_id) else "NOT SET"
        except (keyring.errors.NoKeyringError, KeyringAccessError):
            return "INDISPONIBLE"

    config["tokens"] = {
        "stdr": token_status("stdr"),
        "cnfg": token_status("cnfg"),
    }
    console = Console()
    if json_output:
        console.print_json(data=config)
        return

    table = Table(title="Configuration Concordia CLI", expand=True)
    table.add_column("Section", style="cyan")
    table.add_column("Paramètre")
    table.add_column("Valeur", style="green")
    for section, values in config.items():
        if isinstance(values, dict):
            entries = cast(dict[str, object], values)
            for name, value in entries.items():
                table.add_row(str(section), str(name), str(value))
        else:
            table.add_row("secrets", str(section), str(values))

    console.print(table)
