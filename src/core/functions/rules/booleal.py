"""Module pour les règles booléennes."""
from __future__ import annotations

class Booleal:
    """Classe pour les règles booléennes."""

    def __init__(self, left: bool, right: bool):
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
