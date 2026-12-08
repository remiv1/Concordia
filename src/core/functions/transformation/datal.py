"""Module de transformation des dates."""
from __future__ import annotations

from datetime import timedelta, datetime


class Datal:
    """Classe de transformation des dates."""

    def formater(self, date: str, format_str: str) -> str:
        """Formate une date selon le format spécifié."""
        return datetime.strptime(date, format_str).strftime(format_str)

    def add(self, date: str, days: int = 0, months: int = 0, years: int = 0) -> str:
        """Ajoute des jours, mois ou années à une date."""
        dt = datetime.strptime(date, "%Y-%m-%d")
        if years:
            dt = dt.replace(year=dt.year + years)
        if months:
            month = dt.month - 1 + months
            year = dt.year + month // 12
            month = month % 12 + 1
            dt = dt.replace(year=year, month=month)
        if days:
            dt += timedelta(days=days)
        return dt.strftime("%Y-%m-%d")

    def start_of_month(self, date: str) -> str:
        """Renvoie la date correspondant au premier jour du mois de la date."""
        dt = datetime.strptime(date, "%Y-%m-%d")
        dt = dt.replace(day=1)
        return dt.strftime("%Y-%m-%d")

    def end_of_month(self, date: str) -> str:
        """Renvoie la date correspondant au dernier jour du mois de la date."""
        dt = datetime.strptime(date, "%Y-%m-%d")
        if dt.month == 12:
            dt = dt.replace(month=12, day=31)
        else:
            next_month = dt.replace(month=dt.month + 1, day=1)
            dt = next_month - timedelta(days=1)
        return dt.strftime("%Y-%m-%d")
