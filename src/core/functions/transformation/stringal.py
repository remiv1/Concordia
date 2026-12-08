"""Fonctions de transformation spécifiques aux chaînes de caractères."""
from __future__ import annotations

import re
import unicodedata

class Stringal:
    """Classe regroupant les fonctions de transformation spécifiques aux chaînes de caractères."""
    def strip(self, value: str) -> str:
        """Supprime les espaces en début et fin de chaîne."""
        return value.strip()

    def lstrip(self, value: str) -> str:
        """Supprime les espaces en début de chaîne."""
        return value.lstrip()

    def rstrip(self, value: str) -> str:
        """Supprime les espaces en fin de chaîne."""
        return value.rstrip()

    def lower(self, value: str) -> str:
        """Convertit la chaîne en minuscules."""
        return value.lower()

    def upper(self, value: str) -> str:
        """Convertit la chaîne en majuscules."""
        return value.upper()

    def capitalize(self, value: str) -> str:
        """Met en majuscule la première lettre de la chaîne."""
        return value.capitalize()

    def casefold(self, value: str) -> str:
        """Convertit la chaîne en minuscules de manière insensible à la casse."""
        return value.casefold()

    def replace(self, value: str, old: str, new: str) -> str:
        """Remplace une sous-chaîne par une autre."""
        return value.replace(old, new)

    def regex_replace(self, value: str, pattern: str, replacement: str) -> str:
        """Remplace les occurrences correspondant à une expression régulière par une autre."""
        return re.sub(pattern, replacement, value)

    def remove_prefix(self, value: str, prefix: str) -> str:
        """Supprime un préfixe donné de la chaîne."""
        if value.startswith(prefix):
            return value[len(prefix):]
        return value

    def remove_suffix(self, value: str, suffix: str) -> str:
        """Supprime un suffixe donné de la chaîne."""
        if value.endswith(suffix):
            return value[:-len(suffix)]
        return value

    def substring(self, value: str, start: int, end: int) -> str:
        """Extrait une sous-chaîne de la chaîne."""
        return value[start:end]

    def normalize_whitespace(self, value: str) -> str:
        """Remplace les séquences d'espaces par un seul espace et supprime les espaces
        en début et fin de chaîne.
        """
        return re.sub(r'\s+', ' ', value).strip()

    def remove_accents(self, value: str) -> str:
        """Supprime les accents des caractères de la chaîne."""
        return ''.join(
            c for c in unicodedata.normalize('NFD', value)
            if unicodedata.category(c) != 'Mn'
        )

    def alphanumeric_only(self, value: str) -> str:
        """Supprime tous les caractères non alphanumériques de la chaîne."""
        return re.sub(r'[^a-zA-Z0-9]', '', value)
