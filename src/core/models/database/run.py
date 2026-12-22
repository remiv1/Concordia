"""Persistance de la file de rapprochement et des résultats.

.. class::
    - `Run`: Représente un run de rapprochement avec ses références Bronze, Silver
    et la version du modèle.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    false,
)
from sqlalchemy.dialects.sqlite import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from conf.database import Base
from models.contracts.run import ReviewAction, RunResults, RunStatus


class Run(Base):
    """Exécution de rapprochement et instantané du modèle utilisé.
    
    .. methods::
       - `complete`: Marque le run comme complété avec les résultats et références Silver.
       - `fail`: Marque le run comme échoué avec un code et un message d'erreur.
    """

    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')", name="ck_run_status"
        ),
        ForeignKeyConstraint(
            ["model_id", "model_version"],
            ["model_versions.model_id", "model_versions.version"],
            ondelete="RESTRICT",
        ),
        Index("ix_runs_queue", "status", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        comment="Identifiant unique du run"
    )
    model_id: Mapped[str]
    model_version: Mapped[str]
    model_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        comment="Instantané du modèle utilisé"
    )
    force: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    left_bronze_id: Mapped[UUID] = mapped_column(
        ForeignKey("bronze.id", ondelete="RESTRICT"),
        comment="Référence au jeu Bronze gauche"
    )
    right_bronze_id: Mapped[UUID] = mapped_column(
        ForeignKey("bronze.id", ondelete="RESTRICT"),
        comment="Référence au jeu Bronze droit"
    )
    left_silver_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("silver.id", ondelete="RESTRICT"),
        comment="Référence au jeu Silver gauche"
    )
    right_silver_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("silver.id", ondelete="RESTRICT"),
        comment="Référence au jeu Silver droit",
    )
    status: Mapped[RunStatus] = mapped_column(
        String,
        default="pending",
        comment="Statut du run"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="Date de création du run",
    )
    error: Mapped[dict[str, str] | None] = mapped_column(
        JSONB(none_as_null=True),
        comment="Motif de l'échec"
    )
    results: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True),
        comment="Résultats du run"
    )

    def complete(self, left_silver_id: UUID, right_silver_id: UUID, results: RunResults) -> None:
        """Prépare la publication des résultats et de leurs références Silver."""
        self.left_silver_id = left_silver_id
        self.right_silver_id = right_silver_id
        self.results = results.model_dump(mode="json")
        self.status = "completed"

    def fail(self, code: str, message: str) -> None:
        """Enregistre le motif d'un échec sans publier de résultat."""
        self.error = {"code": code, "message": message}
        self.status = "failed"


class RunReview(Base):
    """Décision humaine conservée séparément du résultat automatique."""

    __tablename__ = "run_reviews"
    __table_args__ = (
        CheckConstraint("candidate_index >= 0", name="ck_review_candidate"),
        CheckConstraint("action IN ('confirm', 'reject')", name="ck_review_action"),
        Index("ix_run_reviews_run_id_id", "run_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="RESTRICT"))
    candidate_index: Mapped[int]
    action: Mapped[ReviewAction] = mapped_column(String)
    reason: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[str] = mapped_column(
        String, default=lambda: datetime.now(timezone.utc).isoformat(),
    )
