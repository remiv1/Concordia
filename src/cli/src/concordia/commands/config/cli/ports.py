"""Gestion des ports de configuration pour la CLI Concordia.

.. cli::
    - `concordia config cli ports`: Définit les ports des services Concordia.

.. functions::
    - `set_ports`: Définit un ou plusieurs ports de service.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import typer

from ....output import console
from ..storage import load_config, save_config

ports_app = typer.Typer(
    no_args_is_help=True,
    help="Gestion des ports de configuration pour la CLI Concordia"
)


@ports_app.callback(invoke_without_command=True)
def set_ports(
    core: int | None = typer.Option(
        None,
        "--core",
        help="Port du coeur API",
    ),
    input_port: int | None = typer.Option(
        None,
        "--input",
        help="Port du service d'entrée",
    ),
    output: int | None = typer.Option(
        None,
        "--output",
        help="Port du service de sortie",
    ),
    ia: int | None = typer.Option(
        None,
        "--ia",
        help="Port du service IA",
    ),
    config_port: int | None = typer.Option(
        None,
        "--config",
        help="Port du service de configuration",
    ),
) -> None:
    """Définit un ou plusieurs ports de service."""
    updates = {
        name: port
        for name, port in (
            ("core", core),
            ("input", input_port),
            ("output", output),
            ("ia", ia),
            ("config", config_port),
        )
        if port is not None
    }

    for port in updates.values():
        if not 1 <= port <= 65535:
            raise typer.BadParameter("Le port doit être compris entre 1 et 65535.")

    if not updates:
        return

    config = load_config()
    config["ports"].update(updates)
    save_config(config)

    console().print("Ports mis à jour.", style="green")
