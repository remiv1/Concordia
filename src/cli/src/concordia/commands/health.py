"""Commandes de santé pour la CLI Concordia.

.. module_author:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 0.1.0
"""
from __future__ import annotations

import json

import requests
import typer
from rich.console import Console
from rich.table import Table

from .config.storage import load_config

health_app = typer.Typer(
    no_args_is_help=False,
    help="Commandes de santé pour la CLI Concordia"
)

def check_health(service: str, address: str, port: int) -> tuple[str, str, str]:
    """Vérifie la santé d'un service Concordia."""
    try:
        response = requests.get(f"http://{address}:{port}/health", timeout=5) # NOSONAR
        if response.status_code == 200:
            return (service, "OK", "[green]Service opérationnel[/green]")
        return (service, "Erreur", f"Code de statut: {response.status_code}")
    except requests.Timeout:
        return (
            service,
            "Erreur",
            f"[red]Délai dépassé en contactant l'instance sur {address}:{port}.[/red]",
        )
    except requests.ConnectionError:
        return (
            service,
            "Erreur",
            f"[red]Instance injoignable sur {address}:{port}. "
            "Vérifiez qu'elle est démarrée et accessible.[/red]",
        )
    except requests.RequestException:
        return (
            service,
            "Erreur",
            f"[red]Échec de la requête health vers {address}:{port}.[/red]",
        )


@health_app.callback(invoke_without_command=True)
def health(
    _ai: bool = typer.Option(
        False,
        "--ai",
        help="Vérifie la santé du port IA"
    ),
    _config: bool = typer.Option(
        False,
        "--config",
        help="Vérifie la santé du port de configuration"
    ),
    _core: bool = typer.Option(
        False,
        "--core",
        help="Vérifie la santé du coeur API",
    ),
    _input: bool = typer.Option(
        False,
        "--input",
        help="Vérifie la santé du port d'entrée",
    ),
    _output: bool = typer.Option(
        False,
        "--output",
        help="Vérifie la santé du port de sortie",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Affiche la sortie au format JSON"
    )
) -> None:
    """Vérifie la santé des différents ports."""
    config = load_config()
    address = str(config["addresses"].get("core", "localhost"))
    ports = config["ports"]
    console = Console()
    table = Table(title="Etat de santé des ports", expand=True)
    table.add_column("Service", style="cyan")
    table.add_column("Statut", style="green")
    table.add_column("Détails")

    if not any([_ai, _config, _core, _input, _output]):
        _ai = _config = _core = _input = _output = True
    if _ai:
        table.add_row(*check_health("IA", address, int(ports["ia"])))
    if _config:
        table.add_row(*check_health("Config", address, int(ports["config"])))
    if _core:
        table.add_row(*check_health("Core", address, int(ports["core"])))
    if _input:
        table.add_row(*check_health("Input", address, int(ports["input"])))
    if _output:
        table.add_row(*check_health("Output", address, int(ports["output"])))

    if json_output:
        console.print(json.dumps({
            "IA": check_health("IA", address, int(ports["ia"])),
            "Config": check_health("Config", address, int(ports["config"])),
            "Core": check_health("Core", address, int(ports["core"])),
            "Input": check_health("Input", address, int(ports["input"])),
            "Output": check_health("Output", address, int(ports["output"])),
        }, indent=2, ensure_ascii=False))
        return

    console.print(table)
