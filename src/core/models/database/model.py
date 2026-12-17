"""Persistance des modèles de réconciliation."""
from __future__ import annotations

from typing import Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.dialects.sqlite import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from conf.database import Base


class Model(Base): # pylint: disable=R0903
    """Identité stable d'un modèle logique."""

    __tablename__ = "models"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    versions: Mapped[list[ModelVersion]] = relationship(
        "ModelVersion", back_populates="model", cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict[str, Any]:
        """Convertit le modèle en dictionnaire."""
        return {
            "id": self.id,
            "versions": [version.to_dict() for version in self.versions],
        }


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
        ForeignKey("models.id", ondelete="CASCADE"),
        primary_key=True,
        description="ID du modèle parent",
    )
    model: Mapped[Model] = relationship(
        "Model", back_populates="versions",
        description="Relation vers le modèle parent",
    )
    version: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        description="identifiant de la version du modèle",
    )
    name: Mapped[str] = mapped_column(
        String, nullable=False,
        description="Nom du modèle",
    )
    description: Mapped[str] = mapped_column(
        String, nullable=False,
        description="Description du modèle",
    )
    status: Mapped[str] = mapped_column(
        String, nullable=False,
        description="Statut de la version du modèle",
    )
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False)
    manager: Mapped[str] = mapped_column(
        String, nullable=False,
        description="Gestionnaire du modèle",
    )
    author: Mapped[str] = mapped_column(
        String, nullable=False,
        description="Auteur du modèle",
    )
    created_at: Mapped[str] = mapped_column(
        String, nullable=False,
        description="Date de création du modèle",
    )
    updated_at: Mapped[str] = mapped_column(
        String, nullable=False,
        description="Date de mise à jour du modèle",
    )
    document: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False,
        description="Contenu JSONB du modèle",
    )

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

    def to_dict(self) -> dict[str, Any]:
        """Convertit la version du modèle en dictionnaire."""
        return {
            "model_id": self.model_id,
            "version": self.version,
            "name": self.name,
            "description": self.description,
            "status": self.status,
            "archived": self.archived,
            "manager": self.manager,
            "author": self.author,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "document": self.document,
        }
