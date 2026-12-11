"""Module pour les règles de chaînes de caractères."""
from __future__ import annotations

import re


class Stringal:
    """Classe pour les règles de chaînes de caractères."""

    def __init__(self, left: str, right: str) -> None:
        """Initialise les chaînes à comparer.

        Args:
            left: La chaîne de gauche.
            right: La chaîne de droite.
        """
        self.left = left
        self.right = right

    def starts_with(self) -> bool:
        """Vérifie si la chaîne de gauche commence par celle de droite.

        Returns:
            ``True`` si la chaîne de gauche commence par celle de droite.
        """
        return self.left.startswith(self.right)

    def ends_with(self) -> bool:
        """Vérifie si la chaîne de gauche se termine par celle de droite.

        Returns:
            ``True`` si la chaîne de gauche se termine par celle de droite.
        """
        return self.left.endswith(self.right)

    def string_similarity(
        self,
        *,
        threshold: float,
        algorithm: str = "levenshtein",
    ) -> bool:
        """Vérifie la similarité de Levenshtein normalisée entre les deux chaînes.

        Args:
            threshold: Seuil inclusif compris entre 0 et 1.
            algorithm: Algorithme à utiliser. Seul ``levenshtein`` est pris en charge.

        Returns:
            ``True`` si la similarité atteint le seuil.

        Raises:
            ValueError: Si le seuil ou l'algorithme n'est pas pris en charge.
        """
        if not 0 <= threshold <= 1:
            raise ValueError("Le seuil de similarité doit être compris entre 0 et 1.")
        if algorithm != "levenshtein":
            raise ValueError(f"Algorithme de similarité non pris en charge : {algorithm}.")

        longest_length = max(len(self.left), len(self.right))
        if longest_length == 0:
            similarity = 1.0
        else:
            distance = _levenshtein_distance(self.left, self.right)
            similarity = 1 - distance / longest_length
        return similarity >= threshold

    def regex_match(
        self,
        *,
        regex_expression: str,
        regex_flags: str = "",
    ) -> bool:
        """Vérifie si les deux chaînes correspondent à la même expression régulière.

        Args:
            regex_expression: Expression régulière à rechercher dans les deux chaînes.
            regex_flags: Drapeaux parmi ``i``, ``m``, ``s`` et ``x``.

        Returns:
            ``True`` si l'expression correspond aux deux chaînes.

        Raises:
            ValueError: Si un drapeau n'est pas pris en charge.
            re.error: Si l'expression régulière est invalide.
        """
        flag_values = {
            "i": re.IGNORECASE,
            "m": re.MULTILINE,
            "s": re.DOTALL,
            "x": re.VERBOSE,
        }
        unknown_flags = set(regex_flags) - flag_values.keys()
        if unknown_flags:
            raise ValueError(
                f"Drapeau regex non pris en charge : {', '.join(sorted(unknown_flags))}."
            )

        flags = re.RegexFlag(0)
        for flag in regex_flags:
            flags |= flag_values[flag]
        pattern = re.compile(regex_expression, flags)
        return pattern.search(self.left) is not None and pattern.search(self.right) is not None


def _levenshtein_distance(left: str, right: str) -> int:
    """Calcule la distance de Levenshtein avec une mémoire linéaire."""
    if len(left) < len(right):
        left, right = right, left

    previous_row = list(range(len(right) + 1))
    for left_index, left_character in enumerate(left, start=1):
        current_row = [left_index]
        for right_index, right_character in enumerate(right, start=1):
            insertion = current_row[right_index - 1] + 1
            deletion = previous_row[right_index] + 1
            substitution = previous_row[right_index - 1] + (left_character != right_character)
            current_row.append(min(insertion, deletion, substitution))
        previous_row = current_row
    return previous_row[-1]
