"""Module pour les règles de chaînes de caractères.

.. class::
    - `Stringal`: Compare des chaînes de caractères.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler


SIMILARITY_ALGORITHMS = ("levenshtein", "jaro_winkler", "token_set_ratio")


class Stringal:
    """Classe pour les règles de chaînes de caractères.

    .. methods::
        - `starts_with`: Vérifie si la chaîne gauche commence par la droite.
        - `ends_with`: Vérifie si la chaîne gauche se termine par la droite.
        - `string_similarity`: Évalue une similarité normalisée entre deux chaînes.
        - `regex_match`: Vérifie une expression régulière sur les deux chaînes.
    """

    def __init__(self, left: str, right: str) -> None:
        """Initialise les chaînes à comparer.

        :param left: Chaîne du côté gauche.
        :type left: str
        :param right: Chaîne du côté droit.
        :type right: str
        """
        self.left = left
        self.right = right

    def starts_with(self) -> bool:
        """Vérifie si la chaîne de gauche commence par celle de droite.

        :returns: ``True`` si la chaîne de gauche commence par celle de droite.
        :rtype: bool
        """
        return self.left.startswith(self.right)

    def ends_with(self) -> bool:
        """Vérifie si la chaîne de gauche se termine par celle de droite.

        :returns: ``True`` si la chaîne de gauche se termine par celle de droite.
        :rtype: bool
        """
        return self.left.endswith(self.right)

    def string_similarity(
        self,
        *,
        threshold: float,
        algorithm: str = "levenshtein",
    ) -> bool:
        """Vérifie la similarité normalisée entre les deux chaînes.

        :param threshold: Seuil inclusif compris entre 0 et 1.
        :type threshold: float
        :param algorithm: ``levenshtein``, ``jaro_winkler`` ou ``token_set_ratio``.
        :type algorithm: str

        :returns: ``True`` si la similarité atteint le seuil.
        :rtype: bool

        :raises ValueError: Si le seuil ou l'algorithme n'est pas pris en charge.
        """
        return self.evaluate_similarity(threshold=threshold, algorithm=algorithm)[0]

    def evaluate_similarity(
        self, *, threshold: float, algorithm: str = "levenshtein"
    ) -> tuple[bool, float]:
        """Calcule la similarité et vérifie son seuil inclusif.

        :param threshold: Seuil compris entre 0 et 1.
        :type threshold: float
        :param algorithm: Algorithme de similarité.
        :type algorithm: str

        :returns: Résultat du critère et similarité mesurée entre 0 et 1.
        :rtype: tuple[bool, float]

        :raises ValueError: Si le seuil ou l'algorithme n'est pas pris en charge.
        """
        if not 0 <= threshold <= 1:
            raise ValueError("Le seuil de similarité doit être compris entre 0 et 1.")
        if algorithm not in SIMILARITY_ALGORITHMS:
            raise ValueError(f"Algorithme de similarité non pris en charge : {algorithm}.")

        longest_length = max(len(self.left), len(self.right))
        if longest_length == 0:
            similarity = 1.0
        elif algorithm == "levenshtein":
            distance = _levenshtein_distance(self.left, self.right)
            similarity = 1 - distance / longest_length
        elif algorithm == "jaro_winkler":
            similarity = JaroWinkler.normalized_similarity(self.left, self.right, processor=None)
        else:
            similarity = fuzz.token_set_ratio(self.left, self.right, processor=None) / 100
        return similarity >= threshold, similarity

    def regex_match(
        self,
        *,
        regex_expression: str,
        regex_flags: str = "",
    ) -> bool:
        """Vérifie si les deux chaînes correspondent à la même expression régulière.

        :param regex_expression: Expression régulière à rechercher dans les deux chaînes.
        :type regex_expression: str
        :param regex_flags: Drapeaux parmi ``i``, ``m``, ``s`` et ``x``.
        :type regex_flags: str

        :returns: ``True`` si l'expression correspond aux deux chaînes.
        :rtype: bool

        :raises ValueError: Si un drapeau n'est pas pris en charge.
        :raises re.error: Si l'expression régulière est invalide.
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
    """Calcule la distance de Levenshtein avec une mémoire linéaire.

    :param left: Première chaîne à comparer.
    :type left: str
    :param right: Seconde chaîne à comparer.
    :type right: str

    :returns: Nombre minimal d'insertions, suppressions ou substitutions.
    :rtype: int
    """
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
