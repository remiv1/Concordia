"""Gestion des sous-commandes de configuration pour la CLI Concordia.

.. cli::
    - `concordia config cli address`: Configure les adresses des services.
    - `concordia config cli erase`: Réinitialise la configuration.
    - `concordia config cli ports`: Configure les ports des services.
    - `concordia config cli show`: Affiche la configuration sans révéler les jetons.
    - `concordia config cli token`: Gère les jetons d'accès.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations
import typer

from .address import address_app
from .erase import erase_app
from .ports import ports_app
from .show import show_app
from .token import token_app

config_cli_app = typer.Typer(
    no_args_is_help=True,
    help="Gestion des sous-commandes de configuration pour la CLI Concordia"
)

config_cli_app.add_typer(address_app, name="address")
config_cli_app.add_typer(erase_app, name="erase")
config_cli_app.add_typer(ports_app, name="ports")
config_cli_app.add_typer(show_app, name="show")
config_cli_app.add_typer(token_app, name="token")
