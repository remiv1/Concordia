"""Consoles destinées aux sorties de la CLI.

.. functions::
    - `console`: Construit une console Rich configurée pour les sorties CLI.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from rich.console import Console


def console(*, error: bool = False) -> Console:
    """Crée une console adaptée aux sorties utilisateur.

    :param error: Utilise la sortie d'erreur plutôt que la sortie standard.
    :type error: bool

    :returns: Console Rich sans interprétation du balisage dans les données.
    :rtype: Console
    """
    return Console(stderr=error, markup=False, highlight=False, soft_wrap=True)
