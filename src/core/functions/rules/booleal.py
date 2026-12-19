"""Module pour les règles booléennes.

.. class::
    - `Booleal`: Compare des valeurs booléennes.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

class Booleal:
    """Classe pour les règles booléennes.

    .. methods::
        - `and_`: Évalue la conjonction logique des deux opérandes.
        - `or_`: Évalue la disjonction logique des deux opérandes.
        - `xor_`: Évalue le OU exclusif des deux opérandes.
    """

    def __init__(self, left: bool, right: bool):
        """Initialise la règle avec ses opérandes booléennes.

        :param left: Valeur booléenne du côté gauche.
        :type left: bool
        :param right: Valeur booléenne du côté droit.
        :type right: bool
        """
        self.left = left
        self.right = right

    def and_(self) -> bool:
        """Effectue l'opération ET logique entre les deux opérandes."""
        return self.left and self.right

    def or_(self) -> bool:
        """Effectue l'opération OU logique entre les deux opérandes."""
        return self.left or self.right

    def xor_(self) -> bool:
        """Effectue l'opération OU exclusif logique entre les deux opérandes."""
        return self.left != self.right
