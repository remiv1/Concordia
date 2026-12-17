"""Consoles destinées aux sorties de la CLI."""
from rich.console import Console


def console(*, error: bool = False) -> Console:
    """Crée une console adaptée aux sorties utilisateur.

    Args:
        error: Utilise la sortie d'erreur plutôt que la sortie standard.

    Returns:
        Console Rich sans interprétation du balisage dans les données.
    """
    return Console(stderr=error, markup=False, highlight=False, soft_wrap=True)
