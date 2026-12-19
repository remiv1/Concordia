"""Réinitialisation de la configuration de la CLI Concordia.

.. cli::
    - `concordia config cli erase`: Réinitialise la configuration et supprime les jetons.

.. functions::
    - `erase`: Réinitialise la configuration et supprime les jetons enregistrés.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import subprocess

import typer
from keyring.errors import KeyringError

from ....output import console
from ..storage import reset_config
from .token import TokenID, delete_token

erase_app = typer.Typer(
    no_args_is_help=False,
    help="Réinitialisation de la configuration de la CLI Concordia",
)


@erase_app.callback(invoke_without_command=True)
def erase(
    yes: bool = typer.Option(
        False,
        "--yes",
        "-y",
        help="Confirme la réinitialisation sans demander de validation interactive",
    ),
) -> None:
    """Restaure la configuration par défaut et supprime les tokens."""
    if not yes:
        typer.confirm(
            "Réinitialiser la configuration et supprimer les tokens ?",
            abort=True,
        )

    reset_config()
    failed_tokens: list[TokenID] = []
    for token_id in ("stdr", "cnfg"):
        try:
            delete_token(token_id)
        except (KeyringError, OSError, RuntimeError, subprocess.SubprocessError):
            failed_tokens.append(token_id)

    if failed_tokens:
        output = console(error=True)
        output.print(
            "Configuration restaurée, mais certains tokens "
            "n'ont pas pu être supprimés.",
            style="yellow",
        )
        for token_id in failed_tokens:
            output.print(f"Échec de suppression du token {token_id}.", style="red")
        raise typer.Exit(code=1)

    console().print("Configuration restaurée et tokens supprimés.", style="green")
