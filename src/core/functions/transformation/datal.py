"""Module de transformation des dates.

.. class::
    - `Datal`: Formate et transforme des valeurs de date.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from datetime import timedelta, datetime
from calendar import monthrange


class Datal:
    """Classe de transformation des dates.

    .. methods::
        - `formater`: Convertit une date vers le format demandé.
        - `add`: Ajoute des jours, mois ou années à une date.
        - `start_of_month`: Renvoie le premier jour du mois.
        - `end_of_month`: Renvoie le dernier jour du mois.
    """

    def __init__(self, value: str) -> None:
        """Initialise la transformation avec la date à traiter.

        :param value: Date source au format ISO ou dans un format pris en charge.
        :type value: str
        """
        self.value = value

    def formater(self, format_str: str) -> str:
        """Formate la date selon le format spécifié."""
        try:
            dt = datetime.fromisoformat(self.value)
        except ValueError:
            dt = datetime.strptime(self.value, format_str)
        return dt.strftime(format_str)

    def add(self, days: int = 0, months: int = 0, years: int = 0) -> str:
        """Ajoute des jours, mois ou années à la date."""
        dt = datetime.strptime(self.value, "%Y-%m-%d")
        if years:
            day = min(dt.day, monthrange(dt.year + years, dt.month)[1])
            dt = dt.replace(year=dt.year + years, day=day)
        if months:
            month = dt.month - 1 + months
            year = dt.year + month // 12
            month = month % 12 + 1
            last_day = monthrange(year, month)[1]
            day = min(dt.day, last_day)
            dt = dt.replace(year=year, month=month, day=day)
        if days:
            dt += timedelta(days=days)
        return dt.strftime("%Y-%m-%d")

    def start_of_month(self) -> str:
        """Renvoie la date correspondant au premier jour du mois de la date."""
        dt = datetime.strptime(self.value, "%Y-%m-%d")
        dt = dt.replace(day=1)
        return dt.strftime("%Y-%m-%d")

    def end_of_month(self) -> str:
        """Renvoie la date correspondant au dernier jour du mois de la date."""
        dt = datetime.strptime(self.value, "%Y-%m-%d")
        if dt.month == 12:
            dt = dt.replace(month=12, day=31)
        else:
            next_month = dt.replace(month=dt.month + 1, day=1)
            dt = next_month - timedelta(days=1)
        return dt.strftime("%Y-%m-%d")
