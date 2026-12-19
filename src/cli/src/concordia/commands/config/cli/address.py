"""Gestion des adresses de configuration pour la CLI Concordia.

.. cli::
    - `concordia config cli address` : Gère les adresses de configuration.

.. functions::
    - `set_addresses`: Définit une ou plusieurs adresses de service.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import typer

from ....output import console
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

    console().print("Adresses mises à jour.", style="green")
