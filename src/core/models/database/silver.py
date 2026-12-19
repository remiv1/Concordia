"""Persistance des jeux de données transformés.

.. class::
    - `Silver`: Représente un jeu transformé et ses références d'audit.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, String, text
from sqlalchemy.dialects.sqlite import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from conf.database import Base
from functions.normalize import Dataset


class Silver(Base):
    """Jeu transformé et références nécessaires à son audit.

    .. methods::
        - `to_dict`: Sérialise le jeu Silver sous forme de dictionnaire.
        - `from_dict`: Reconstruit un jeu Silver depuis un dictionnaire.
    """

    __tablename__ = "silver"
    __table_args__ = (
        CheckConstraint("side IN ('left', 'right')", name="ck_silver_side"),
        ForeignKeyConstraint(
            ["model_id", "model_version"],
            ["model_versions.model_id", "model_versions.version"],
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        comment="Identifiant unique du jeu Silver"
    )
    bronze_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("bronze.id", ondelete="SET NULL"),
        nullable=True,
        comment="Identifiant du jeu Bronze associé"
    )
    model_id: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Identifiant du modèle"
    )
    model_version: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Version du modèle"
    )
    side: Mapped[str] = mapped_column(
        String(5),
        nullable=False,
        comment="Côté du jeu ('left' ou 'right')"
    )
    data: Mapped[Dataset] = mapped_column(
        JSONB,
        nullable=False,
        comment="Données transformées"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        comment="Date de création du jeu Silver"
    )

    def to_dict(self) -> dict[str, object]:
        """Convertit l'objet Silver en dictionnaire."""
        return {
            "id": self.id,
            "bronze_id": self.bronze_id,
            "model_id": self.model_id,
            "model_version": self.model_version,
            "side": self.side,
            "data": self.data,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> Silver:
        """Crée un objet Silver à partir d'un dictionnaire."""
        return cls(
            id=data.get("id"),
            bronze_id=data.get("bronze_id"),
            model_id=data.get("model_id"),
            model_version=data.get("model_version"),
            side=data.get("side"),
            data=data.get("data"),
            created_at=data.get("created_at"),
        )
