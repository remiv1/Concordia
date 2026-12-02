"""Gestion des adresses de configuration pour la CLI Concordia."""
from __future__ import annotations

import typer
from rich.console import Console

from ..storage import load_config, save_config

address_app = typer.Typer(
    no_args_is_help=True,
    help="Gestion des adresses de configuration pour la CLI Concordia",
)


@address_app.callback(invoke_without_command=True)
def set_addresses(
    core: str | None = typer.Option(
        None,
        "--core",
        help="Adresse de l'instance Concordia",
    ),
    cli_address: str | None = typer.Option(
        None,
        "--cli",
        help="Adresse du poste exécutant la CLI",
    ),
) -> None:
    """Définit une ou plusieurs adresses."""
    updates = {
        name: address.strip()
        for name, address in (("core", core), ("cli", cli_address))
        if address is not None
    }

    for address in updates.values():
        if not address:
            raise typer.BadParameter("L'adresse ne peut pas être vide.")

    if not updates:
        return

    config = load_config()
    config["addresses"].update(updates)
    save_config(config)

    Console().print("[green]Adresses mises à jour.[/green]")
