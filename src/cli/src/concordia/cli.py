"""
Concordia CLI

Interface en ligne de commande pour le projet Concordia.

.. module_author:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 0.1.0
"""
from __future__ import annotations

from importlib.metadata import metadata, version
from pathlib import Path

import typer
from platformdirs import user_config_dir

from .commands import config_app, health_app, model_app, ports_app
from .output import console

CONFIG_DIR = Path(user_config_dir("concordia-cli", "Concordia"))
CONFIG_FILE = CONFIG_DIR / "config.toml"

app = typer.Typer(
    no_args_is_help=True,
    help="Concordia CLI"
)
app.add_typer(config_app, name="config")
app.add_typer(health_app, name="health")
app.add_typer(model_app, name="model")
app.add_typer(ports_app, name="ports")

def show_version(value: bool) -> bool:
    """Affiche la version de la CLI si `value` est True."""
    if value:
        name_mail = metadata("concordia-cli")["Author-email"].split("|")
        name = name_mail[0].replace("\"", "").strip()
        mail = name_mail[1].strip()
        version_str = version("concordia_cli")
        url = metadata("concordia-cli")["Project-URL"]
        output = console()
        output.print(f"Concorida-CLI                {" " * 20}{version_str}")
        output.print(f"Developped and maintained by {" " * 20}{name}")
        output.print(f"Read more in                 {" " * 20}{url}")
        output.print(f"Contact for more at          {" " * 20}{mail}")
        raise typer.Exit()
    return value

def main() -> None:
    """Point d'entrée principal de la CLI Concordia."""
    app()

@app.callback()
def callback(
    version_flag: bool = typer.Option( # pylint: disable=W0613
        False,
        "--version",
        "-v",
        is_eager=True,
        callback=show_version,
        help="Affiche la version de la CLI",
    )
) -> None:
    """Callback pour la CLI Concordia."""
    pass # pylint: disable=W0107
