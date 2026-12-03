"""Module pour la gestion des inputs dans la base de données."""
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

class Input(Base):
    """Classe représentant un input dans la base de données."""
    __tablename__ = "inputs"
    __table_args__ = (
        CheckConstraint(
            f"side IN ({Side.as_sql_values()})",
            name="ck_side",
        ),
        Index("uq_inputs_source_sha256", "source_sha256", unique=True),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        comment="Identifiant unique de l'input.",
    )
    side: Mapped[str] = mapped_column(
        String(5),
        nullable=False,
        comment="Côté de l'input.",
    )
    source_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="SHA-256 du fichier source.",
    )
    data: Mapped[JSONB] = mapped_column(
        JSONB,
        nullable=False,
        comment="Données importées lors d'un input décorellé.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        comment="Date de création de l'input.",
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
    ) -> 'Input':
        """Crée une instance d'Input à partir des données importées."""
        return cls(
            side=side.value,
            source_sha256=source_sha256,
            data=dataset,
        )
