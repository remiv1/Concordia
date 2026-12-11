"""Persistance des modèles de réconciliation."""
from __future__ import annotations

from typing import Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.dialects.sqlite import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from conf.database import Base


class Model(Base):
    """Identité stable d'un modèle logique."""

    __tablename__ = "models"

    id: Mapped[str] = mapped_column(String, primary_key=True)


class ModelVersion(Base):
    """Version d'un modèle et son contenu déclaratif."""

    __tablename__ = "model_versions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'TEST', 'SURVEY', 'AUTONOMOUS')",
            name="ck_model_version_status",
        ),
    )

    model_id: Mapped[str] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False)
    manager: Mapped[str] = mapped_column(String, nullable=False)
    author: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
    document: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    def to_document(self) -> dict[str, Any]:
        """Reconstruit le document à partir des colonnes et du contenu JSONB."""
        return {
            "model": {
                "id": self.model_id,
                "name": self.name,
                "description": self.description,
                "version": self.version,
                "status": self.status,
                "archived": self.archived,
                "metadata": {
                    "manager": self.manager,
                    "author": self.author,
                    "created_at": self.created_at,
                    "updated_at": self.updated_at,
                },
            },
            **self.document,
        }
