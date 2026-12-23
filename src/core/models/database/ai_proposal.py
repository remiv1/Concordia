"""Persistance des propositions IA d'évolution d'un modèle."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, String
from sqlalchemy.dialects.sqlite import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from conf.database import Base


type ProposalStatus = Literal["pending", "rejected", "applied"]


class AIModelProposal(Base):
    """Proposition indépendante des décisions sur les opérations."""

    __tablename__ = "ai_model_proposals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["model_id", "base_version"],
            ["model_versions.model_id", "model_versions.version"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('pending', 'rejected', 'applied')", name="ck_ai_proposal_status"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    model_id: Mapped[str] = mapped_column(String)
    base_version: Mapped[str] = mapped_column(String)
    base_document: Mapped[dict[str, Any]] = mapped_column(JSONB)
    document: Mapped[dict[str, Any]] = mapped_column(JSONB)
    explanation: Mapped[str] = mapped_column(String)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    status: Mapped[ProposalStatus] = mapped_column(String, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
    )
