"""Module pour les règles de données."""
from __future__ import annotations

from calendar import monthrange
from datetime import datetime, timedelta

class Datal:
    """Classe pour les règles de données."""

    def __init__(self, left: str, right: str):
        self.left = left
        self.right = right

    def tolerance( # pylint: disable=R0913
        self,
        *,
        years: int = 0,
        months: int = 0,
        days: int = 0,
        hours: int = 0,
        minutes: int = 0,
        seconds: int = 0,
    ) -> bool:
        """Vérifie si la différence entre les deux dates est dans la tolérance spécifiée."""
        left_date = datetime.fromisoformat(self.left)
        right_date = datetime.fromisoformat(self.right)
        earlier_date, later_date = sorted((left_date, right_date))
        total_months = years * 12 + months
        year_offset, month_index = divmod(earlier_date.month - 1 + total_months, 12)
        target_year = earlier_date.year + year_offset
        target_month = month_index + 1
        target_day = min(earlier_date.day, monthrange(target_year, target_month)[1])
        limit = earlier_date.replace(
            year=target_year,
            month=target_month,
            day=target_day,
        ) + timedelta(
            days=days,
            hours=hours,
            minutes=minutes,
            seconds=seconds,
        )
        return later_date <= limit

    def date_before(self, *, equal_allowed: bool = False) -> bool:
        """Vérifie si la date de gauche est avant la date de droite."""
        left_date = datetime.fromisoformat(self.left)
        right_date = datetime.fromisoformat(self.right)
        if equal_allowed:
            return left_date <= right_date
        return left_date < right_date

    def date_after(self, *, equal_allowed: bool = False) -> bool:
        """Vérifie si la date de gauche est après la date de droite."""
        left_date = datetime.fromisoformat(self.left)
        right_date = datetime.fromisoformat(self.right)
        if equal_allowed:
            return left_date >= right_date
        return left_date > right_date
