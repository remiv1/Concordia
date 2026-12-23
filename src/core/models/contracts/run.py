"""Contrats de préparation des données d'un run.

.. class::
    - `RunSource`: Source d'un côté, fournie directement ou référencée en Bronze.
    - `TransformRequest`: Paramètres nécessaires à la préparation d'un run.
    - `TransformSideResult`: Résultat d'un côté du run.
    - `TransformResult`: Résultat des deux côtés d'un run.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    AliasChoices,
    AliasPath,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    model_validator,
)

from .model import ModelStatus, Thresholds


type JsonScalar = StrictStr | StrictInt | StrictFloat | StrictBool | None
type JsonDataset = list[dict[str, JsonScalar]]


class RunSource(BaseModel):
    """Source d'un côté, fournie directement ou référencée en Bronze.

    .. methods::
        - `validate_source`: Vérifie qu'une seule forme de source est fournie.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    bronze_id: UUID | None = None
    data: JsonDataset | None = None

    @model_validator(mode="after")
    def validate_source(self) -> RunSource:
        """Vérifie qu'une seule source est fournie."""
        if (self.bronze_id is None) == (self.data is None):
            raise ValueError("Fournir soit bronze_id, soit data.")
        return self


class TransformRequest(BaseModel):
    """Paramètres de préparation des deux jeux d'un run."""

    model_config = ConfigDict(extra="forbid")

    model_id: str
    model_version: str
    left: RunSource
    right: RunSource


class TransformSideResult(BaseModel):
    """Identifiants et données d'un jeu préparé."""

    bronze_id: UUID
    silver_id: UUID
    data: JsonDataset


class TransformResult(BaseModel):
    """Résultat de la préparation des deux côtés."""

    left: TransformSideResult
    right: TransformSideResult


type RunStatus = Literal["pending", "running", "completed", "failed"]
type RuleResult = Literal["passed", "failed", "not_evaluable"]
type DecisionStatus = Literal["match", "ambiguous", "below_threshold"]
type DecisionReason = Literal[
    "threshold_reached", "below_match_threshold", "overlap", "equal_score",
    "below_ambiguous_threshold",
]
type ReviewAction = Literal["confirm", "reject"]


class ReviewRequest(BaseModel):
    """Décision humaine sur un candidat ambigu et révision attendue."""

    model_config = ConfigDict(extra="forbid")

    candidate_index: StrictInt = Field(ge=0)
    action: ReviewAction | Literal["confirm_exclusive"]
    reason: str | None = Field(default=None, max_length=2000)
    expected_revision: StrictInt = Field(ge=0)


class ReviewEvent(BaseModel):
    """Trace d'une décision humaine sur une proposition automatique."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_index: int
    action: ReviewAction
    reason: str | None
    created_at: datetime


class _RunReferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str = Field(min_length=1)
    left_bronze_id: UUID
    right_bronze_id: UUID


class RunCreate(_RunReferences):
    """Identifie le modèle et les sources Bronze ; la version est facultative."""

    model_version: str | None = None
    force: StrictBool = False


class RunError(BaseModel):
    """Décrit un échec consultable du run."""

    code: str
    message: str


class RunDetails(_RunReferences):
    """Expose l'état du run et ses références, sans recopier les jeux."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    model_name: str = Field(
        validation_alias=AliasChoices("model_name", AliasPath("model_snapshot", "model", "name")),
    )
    model_version: str
    status: RunStatus
    created_at: datetime
    left_silver_id: UUID | None
    right_silver_id: UUID | None
    error: RunError | None


class RunReportSettings(BaseModel):
    """Expose la configuration du rapport figée au lancement du run."""

    model_status: ModelStatus
    test_report: list[Any] | dict[str, Any]
    rule_ids: list[str]


class AuditOperation(BaseModel):
    """Décrit une opération appliquée pendant une transformation."""

    model_config = ConfigDict(extra="forbid")

    operation: str
    parameters: dict[str, JsonValue]
    before: JsonScalar | dict[str, JsonScalar]
    after: JsonScalar | dict[str, JsonScalar]


class TransformationAudit(BaseModel):
    """Trace une transformation sur un champ ou plusieurs champs."""

    model_config = ConfigDict(extra="forbid")

    input: str | list[str]
    output: str | None
    operations: list[AuditOperation]


class AuditRow(BaseModel):
    """Trace les transformations d'une ligne de données."""

    model_config = ConfigDict(extra="forbid")

    line: int = Field(gt=0)
    input: dict[str, JsonScalar]
    transformations: list[TransformationAudit]
    output: dict[str, JsonScalar]


class SilverAudit(BaseModel):
    """Relie une trace rejouée à son jeu Silver."""

    model_config = ConfigDict(extra="forbid")

    silver_id: UUID
    model_id: str
    model_version: str
    side: Literal["left", "right"]
    matches_silver: bool
    rows: list[AuditRow]


class BronzeAudit(BaseModel):
    """Regroupe les audits des jeux Silver associés à un Bronze."""

    model_config = ConfigDict(extra="forbid")

    bronze_id: UUID
    side: Literal["left", "right"]
    audits: list[SilverAudit]


class RunPage(BaseModel):
    """Page de runs disponible pour la consultation."""

    model_config = ConfigDict(extra="forbid")

    items: list[RunDetails]
    total: int = Field(ge=0)
    limit: int = Field(gt=0)
    offset: int = Field(ge=0)


class RuleEvaluation(BaseModel):
    """Conserve les valeurs et paramètres utilisés pour évaluer une règle."""

    result: RuleResult
    operation: str
    mapping: str
    left_field: str
    right_field: str
    left_value: JsonScalar | Decimal = None
    right_value: JsonScalar | Decimal = None
    parameters: dict[str, Any]
    similarity: float | None = None
    measurements: dict[str, Decimal | float] = Field(default_factory=dict)


class ScoreStep(BaseModel):
    """Décrit la contribution d'une étape de la politique."""

    rules: list[str]
    logic: Literal["and", "or", "xor"] | None
    weight: Decimal
    contribution: Decimal
    evaluated: bool
    condition_met: bool | None
    stop: bool


class RunOperation(BaseModel):
    """Associe une ligne d'origine à son numéro dans le jeu importé."""

    line: int
    data: dict[str, JsonScalar]


class DecisionOutcome(BaseModel):
    """Résultat commun d'un candidat, avec des numéros de ligne à partir de 1."""

    left: tuple[int, ...]
    right: tuple[int, ...]
    score: Decimal
    status: DecisionStatus
    reason: DecisionReason
    rule_results: dict[str, RuleResult]
    missing_fields: dict[str, tuple[str, ...]]


class RunDecision(DecisionOutcome):
    """Décrit le résultat et l'explication d'un candidat retenu."""

    model_config = ConfigDict(from_attributes=True)

    thresholds: Thresholds | None = None
    rule_details: dict[str, RuleEvaluation] | None = None
    score_details: list[ScoreStep] | None = None
    left_operations: list[RunOperation] | None = None
    right_operations: list[RunOperation] | None = None
    review: ReviewEvent | None = None


class RunResults(BaseModel):
    """Regroupe les décisions publiées et leurs compteurs."""

    decisions: list[RunDecision]
    matches: int
    ambiguous: int
    unmatched_left: list[RunOperation] | None = None
    unmatched_right: list[RunOperation] | None = None
    below_threshold: list[RunDecision] | None = None
    reviews: list[ReviewEvent] = Field(default_factory=list[ReviewEvent])
    review_revision: int = 0
