"""Persistance des modèles de réconciliation.

.. class::
    - `Model`: Identité stable et versions d'un modèle logique.
    - `ModelVersion`: Version persistée et contenu déclaratif du modèle.

.. functions::
    - `version_key`: Convertit une version sémantique en clé de tri.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.dialects.sqlite import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from conf.database import Base
from models.contracts.model import MODEL_STATUSES


def version_key(version: str) -> tuple[int, ...]:
    """Convertit une version sémantique ``X.Y.Z`` en clé de tri numérique."""
    return tuple(int(part) for part in version.split("."))


class Model(Base): # pylint: disable=R0903
    """Identité stable d'un modèle logique.

    .. methods::
        - `to_document`: Reconstruit le document d'une version du modèle.
        - `to_dict`: Sérialise l'identité et les versions du modèle.
    """

    __tablename__ = "models"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    versions: Mapped[list[ModelVersion]] = relationship(
        "ModelVersion", back_populates="model", cascade="all, delete-orphan"
    )

    def to_document(self, version: str | None = None) -> dict[str, Any]:
        """Reconstruit la version demandée ou la dernière version sémantique.

        :param version: Version à sélectionner, ou ``None`` pour la plus récente
        :type version: str | None
        :returns: Document déclaratif complet
        :rtype: dict[str, Any]
        :raises KeyError: Si la version demandée ou une version quelconque est absente
        """
        if version is None:
            if not self.versions:
                raise KeyError(self.id)
            selected = max(self.versions, key=lambda item: version_key(item.version))
        else:
            selected = next((item for item in self.versions if item.version == version), None)
            if selected is None:
                raise KeyError(version)
        return selected.to_document()

    def to_dict(self) -> dict[str, Any]:
        """Convertit le modèle en dictionnaire."""
        return {
            "id": self.id,
            "versions": [version.to_dict() for version in self.versions],
        }


class ModelVersion(Base):
    """Version d'un modèle et son contenu déclaratif.

    .. methods::
        - `to_document`: Reconstruit le document complet de la version.
        - `to_dict`: Sérialise les métadonnées et le document de la version.
    """

    __tablename__ = "model_versions"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(status) for status in MODEL_STATUSES)})",
            name="ck_model_version_status",
        ),
    )

    model_id: Mapped[str] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"),
        primary_key=True,
        comment="ID du modèle parent",
    )
    model: Mapped[Model] = relationship(
        "Model", back_populates="versions",
        doc="Relation vers le modèle parent",
    )
    version: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        comment="identifiant de la version du modèle",
    )
    name: Mapped[str] = mapped_column(
        String, nullable=False,
        comment="Nom du modèle",
    )
    description: Mapped[str] = mapped_column(
        String, nullable=False,
        comment="Description du modèle",
    )
    status: Mapped[str] = mapped_column(
        String, nullable=False,
        comment="Statut de la version du modèle",
    )
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False)
    manager: Mapped[str] = mapped_column(
        String, nullable=False,
        comment="Gestionnaire du modèle",
    )
    author: Mapped[str] = mapped_column(
        String, nullable=False,
        comment="Auteur du modèle",
    )
    created_at: Mapped[str] = mapped_column(
        String, nullable=False,
        comment="Date de création du modèle",
    )
    updated_at: Mapped[str] = mapped_column(
        String, nullable=False,
        comment="Date de mise à jour du modèle",
    )
    document: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False,
        comment="Contenu JSONB du modèle",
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
