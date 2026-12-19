"""Fonctions de transformation spécifiques aux chaînes de caractères.

.. class::
    - `Stringal`: Applique des transformations à des chaînes de caractères.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import re
import unicodedata

class Stringal:
    """Classe regroupant les fonctions de transformation spécifiques aux chaînes de caractères.

    .. methods::
        - `strip`: Supprime les espaces en début et fin de chaîne.
        - `lstrip`: Supprime les espaces en début de chaîne.
        - `rstrip`: Supprime les espaces en fin de chaîne.
        - `lower`: Convertit la chaîne en minuscules.
        - `upper`: Convertit la chaîne en majuscules.
        - `capitalize`: Met la première lettre en majuscule.
        - `casefold`: Normalise la casse pour les comparaisons.
        - `replace`: Remplace une sous-chaîne.
        - `regex_replace`: Remplace les occurrences d'une expression régulière.
        - `remove_prefix`: Supprime le préfixe indiqué.
        - `remove_suffix`: Supprime le suffixe indiqué.
        - `substring`: Extrait une tranche de la chaîne.
        - `normalize_whitespace`: Réduit les espaces consécutifs.
        - `remove_accents`: Supprime les accents.
        - `alphanumeric_only`: Conserve uniquement les caractères alphanumériques.
    """

    def __init__(self, value: str) -> None:
        """Initialise la classe Stringal."""
        self.value = value

    def strip(self) -> str:
        """Supprime les espaces en début et fin de chaîne."""
        return self.value.strip()

    def lstrip(self) -> str:
        """Supprime les espaces en début de chaîne."""
        return self.value.lstrip()

    def rstrip(self) -> str:
        """Supprime les espaces en fin de chaîne."""
        return self.value.rstrip()

    def lower(self) -> str:
        """Convertit la chaîne en minuscules."""
        return self.value.lower()

    def upper(self) -> str:
        """Convertit la chaîne en majuscules."""
        return self.value.upper()

    def capitalize(self) -> str:
        """Met en majuscule la première lettre de la chaîne."""
        return self.value.capitalize()

    def casefold(self) -> str:
        """Convertit la chaîne en minuscules de manière insensible à la casse."""
        return self.value.casefold()

    def replace(self, *, old: str, new: str) -> str:
        """Remplace une sous-chaîne par une autre."""
        return self.value.replace(old, new)

    def regex_replace(self, *, pattern: str, replacement: str) -> str:
        """Remplace les occurrences correspondant à une expression régulière par une autre."""
        return re.sub(pattern, replacement, self.value)

    def remove_prefix(self, *, prefix: str) -> str:
        """Supprime un préfixe donné de la chaîne."""
        if len(prefix) == 0:
            return self.value
        if self.value.startswith(prefix):
            return self.value[len(prefix):]
        return self.value

    def remove_suffix(self, *, suffix: str) -> str:
        """Supprime un suffixe donné de la chaîne."""
        if len(suffix) == 0:
            return self.value
        if self.value.endswith(suffix):
            return self.value[:-len(suffix)]
        return self.value

    def substring(self, *, start: int, end: int) -> str:
        """Extrait une sous-chaîne de la chaîne."""
        return self.value[start:end]

    def normalize_whitespace(self) -> str:
        """Remplace les séquences d'espaces par un seul espace et supprime les espaces
        en début et fin de chaîne.
        """
        return re.sub(r'\s+', ' ', self.value).strip()

    def remove_accents(self) -> str:
        """Supprime les accents des caractères de la chaîne."""
        return ''.join(
            c for c in unicodedata.normalize('NFD', self.value)
            if unicodedata.category(c) != 'Mn'
        )

    def alphanumeric_only(self) -> str:
        """Supprime tous les caractères non alphanumériques de la chaîne."""
        return re.sub(r'[^a-zA-Z0-9]', '', self.value)
