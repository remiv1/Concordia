"""Modèle de persistance des jeux de données Bronze.

.. class::
    - `Bronze`: Représente un jeu de données importé avant transformation.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4, UUID
from datetime import datetime

from sqlalchemy import String, CheckConstraint, DateTime, Index, text
from sqlalchemy.dialects.sqlite import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from conf.database import Base
from models.contracts.input import Side
from functions.normalize import Dataset

class Bronze(Base):
    """Jeu de données initial conservé en Bronze.

    .. methods::
        - `to_dict`: Sérialise le jeu Bronze sous forme de dictionnaire.
        - `from_dataset`: Construit un jeu Bronze depuis des données importées.
    """
    __tablename__ = "bronze"
    __table_args__ = (
        CheckConstraint(
            f"side IN ({Side.as_sql_values()})",
            name="ck_side",
        ),
        Index("uq_bronze_source_sha256", "source_sha256", unique=True),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        comment="Identifiant unique du jeu Bronze.",
    )
    side: Mapped[str] = mapped_column(
        String(5),
        nullable=False,
        comment="Côté du jeu Bronze.",
    )
    source_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="SHA-256 du fichier source.",
    )
    data: Mapped[Dataset] = mapped_column(
        JSONB,
        nullable=False,
        comment="Données importées dans le jeu Bronze.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        comment="Date de création du jeu Bronze.",
    )

    def to_dict(self) -> dict[str, Any]:
        """Convertit l'instance en dictionnaire."""
        return {
            "id": self.id,
            "side": self.side,
            "data": self.data,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dataset(
        cls,
        dataset: Dataset,
        side: Side,
        source_sha256: str,
    ) -> 'Bronze':
        """Crée une instance Bronze à partir des données importées."""
        return cls(
            side=side.value,
            source_sha256=source_sha256,
            data=dataset,
        )
