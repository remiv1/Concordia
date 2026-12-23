"""Préparation et persistance des jeux de données d'un run.

.. errorclass::
    - `RunReferenceError`: Une référence ou une donnée source est introuvable.
    - `RunTransformationError`: La transformation d'un jeu Bronze a échoué.
    - `RunPersistenceError`: Les jeux Silver n'ont pas pu être enregistrés.

.. class::
    - `RunRepository`: Prépare et persiste les jeux de données d'un run.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import hashlib
import json
import logging
from uuid import UUID
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from functions.normalize import Dataset
from functions.reconciliation import (
    DEFAULT_MAX_CANDIDATES, CandidateLimitError, Reconciler, ReconciliationError,
)
from functions.transformation.dataset import DatasetTransformer
from models.contracts.input import Side
from models.contracts.model import ModelDocument
from models.contracts.run import (
    AuditRow,
    BronzeAudit,
    ReviewEvent,
    ReviewRequest,
    RunCreate,
    RunDecision,
    RunDetails,
    RunOperation,
    RunResults,
    RunSource,
    RunPage,
    SilverAudit,
    TransformRequest,
    TransformResult,
    TransformSideResult,
)
from models.database.bronze import Bronze
from models.database.model import ModelVersion, version_key
from models.database.run import Run, RunReview
from models.database.silver import Silver

logger = logging.getLogger(__name__)


class RunReferenceError(ValueError):
    """Une référence du run est introuvable."""


class RunStateError(ValueError):
    """Une transition de cycle de vie du run est interdite."""


class RunTransformationError(ValueError):
    """Une transformation a échoué après persistance des jeux Bronze."""

    def __init__(self, message: str, left_id: UUID, right_id: UUID) -> None:
        """Associe l'erreur aux identifiants Bronze déjà persistés.

        :param message: Description de l'échec de transformation.
        :type message: str
        :param left_id: Identifiant Bronze du côté gauche.
        :type left_id: UUID
        :param right_id: Identifiant Bronze du côté droit.
        :type right_id: UUID
        """
        super().__init__(message)
        self.left_id = left_id
        self.right_id = right_id


class RunPersistenceError(RuntimeError):
    """Les jeux Silver n'ont pas pu être enregistrés."""

    def __init__(self, left_id: UUID, right_id: UUID) -> None:
        """Associe l'erreur aux identifiants Bronze des deux côtés.

        :param left_id: Identifiant Bronze du côté gauche.
        :type left_id: UUID
        :param right_id: Identifiant Bronze du côté droit.
        :type right_id: UUID
        """
        super().__init__("Impossible d'enregistrer les jeux Silver.")
        self.left_id = left_id
        self.right_id = right_id


class RunRepository:
    """Prépare et enregistre les données des deux côtés.

    .. methods::
        - `prepare`: Persiste les jeux Bronze, transforme les données et crée les jeux Silver.
        - `audit`: Fournit l'audit d'un enregistrement Bronze.
    """

    def __init__(self, session: Session) -> None:
        """Initialise le dépôt avec la session de base de données.

        :param session: Session SQLAlchemy utilisée pour les opérations.
        :type session: Session
        """
        self.session = session

    def enqueue(self, request: RunCreate) -> Run:
        """Inscrit un run après contrôle des références et capture du modèle."""
        try:
            model = (
                self._latest_active_model(request.model_id)
                if request.model_version is None
                else self._model(request.model_id, request.model_version)
            )
            self._ensure_usable_model(model)
            self._get_bronze(request.left_bronze_id, Side.LEFT)
            self._get_bronze(request.right_bronze_id, Side.RIGHT)
            run = Run(
                **request.model_dump(exclude={"model_version"}),
                model_version=model.version,
                model_snapshot=model.to_document(),
            )
            self.session.add(run)
            self.session.commit()
        except (SQLAlchemyError, RunReferenceError):
            self.session.rollback()
            raise
        return run

    def get(self, run_id: UUID) -> Run:
        """Retourne le run demandé ou signale son absence."""
        run = self.session.get(Run, run_id)
        if run is None:
            raise RunReferenceError("Run introuvable.")
        return run

    def reviews(self, run_id: UUID) -> list[ReviewEvent]:
        """Retourne l'historique des décisions humaines d'un run."""
        events = self.session.scalars(
            select(RunReview).where(RunReview.run_id == run_id).order_by(RunReview.id)
        )
        return [ReviewEvent.model_validate(event) for event in events]

    def results(self, run: Run) -> RunResults:
        """Projette les décisions humaines sans modifier le résultat automatique."""
        if run.status != "completed":
            raise RunStateError("Les résultats ne sont disponibles qu'après le run.")
        results = RunResults.model_validate(run.results)
        results.reviews = self.reviews(run.id)
        latest = {event.candidate_index: event for event in results.reviews}
        results.review_revision = results.reviews[-1].id if results.reviews else 0
        confirmed_left: set[int] = set()
        confirmed_right: set[int] = set()
        for index, event in latest.items():
            candidate = results.decisions[index]
            candidate.review = event
            results.ambiguous -= 1
            if event.action == "confirm":
                results.matches += 1
                confirmed_left.update(candidate.left)
                confirmed_right.update(candidate.right)
        if results.unmatched_left is not None:
            results.unmatched_left = [
                row for row in results.unmatched_left if row.line not in confirmed_left
            ]
        if results.unmatched_right is not None:
            results.unmatched_right = [
                row for row in results.unmatched_right if row.line not in confirmed_right
            ]
        return results

    def review(self, run_id: UUID, request: ReviewRequest) -> ReviewEvent:
        """Enregistre une décision humaine si la révision et les lignes sont compatibles."""
        try:
            run = self.session.scalars(
                update(Run).where(Run.id == run_id).values(status=Run.status).returning(Run),
                execution_options={"populate_existing": True},
            ).one_or_none()
            if run is None:
                raise RunReferenceError("Run introuvable.")
            if run.status != "completed":
                raise RunStateError("Seul un run terminé peut être examiné.")
            results = self.results(run)
            if request.expected_revision != results.review_revision:
                raise RunStateError("Les décisions ont changé. Actualisez le run.")
            if request.candidate_index >= len(results.decisions):
                raise RunReferenceError("Proposition introuvable.")
            candidate = results.decisions[request.candidate_index]
            if candidate.status != "ambiguous":
                raise RunStateError("Seules les propositions ambiguës peuvent être examinées.")
            if request.action in ("confirm", "confirm_exclusive"):
                self._validate_confirmation(results, request.candidate_index)
            if request.action == "confirm_exclusive":
                self._reject_alternatives(run_id, results, request.candidate_index)
            event = RunReview(
                run_id=run_id, candidate_index=request.candidate_index,
                action="reject" if request.action == "reject" else "confirm",
                reason=request.reason,
            )
            self.session.add(event)
            self.session.flush()
            response = ReviewEvent.model_validate(event)
            self.session.commit()
        except (SQLAlchemyError, RunReferenceError, RunStateError):
            self.session.rollback()
            raise
        return response

    def _reject_alternatives(self, run_id: UUID, results: RunResults, index: int) -> None:
        candidate = results.decisions[index]
        left, right = set(candidate.left), set(candidate.right)
        for other_index, other in enumerate(results.decisions):
            if other_index == index or other.status != "ambiguous":
                continue
            if other.review is not None and other.review.action == "reject":
                continue
            if left.intersection(other.left) or right.intersection(other.right):
                self.session.add(RunReview(
                    run_id=run_id, candidate_index=other_index, action="reject",
                    reason=f"Incompatible avec la proposition {index + 1} confirmée.",
                ))

    @staticmethod
    def _validate_confirmation(results: RunResults, index: int) -> None:
        candidate = results.decisions[index]
        left, right = candidate.left_operations, candidate.right_operations
        if (
            results.unmatched_left is None or results.unmatched_right is None
            or not left or not right
            or tuple(row.line for row in left) != candidate.left
            or tuple(row.line for row in right) != candidate.right
        ):
            raise RunStateError("Les données historiques ne permettent pas cette confirmation.")
        RunRepository._validate_no_overlap(results, index)
        if candidate.review is None or candidate.review.action != "confirm":
            available_left = {row.line for row in results.unmatched_left}
            available_right = {row.line for row in results.unmatched_right}
            if (
                not set(candidate.left) <= available_left
                or not set(candidate.right) <= available_right
            ):
                raise RunStateError("Les lignes de cette proposition ne sont plus disponibles.")

    @staticmethod
    def _validate_no_overlap(results: RunResults, index: int) -> None:
        candidate = results.decisions[index]
        for other_index, other in enumerate(results.decisions):
            if other_index == index:
                continue
            confirmed = other.status == "match" or (
                other.review is not None and other.review.action == "confirm"
            )
            if confirmed and (set(candidate.left) & set(other.left)
                              or set(candidate.right) & set(other.right)):
                raise RunStateError("Une ligne est déjà utilisée par un rapprochement confirmé.")

    def list_runs(
        self,
        limit: int,
        offset: int,
        status: str | None = None,
    ) -> RunPage:
        """Retourne une page de runs et le nombre total correspondant."""
        statement = select(Run)
        count_statement = select(func.count()).select_from(Run) # pylint: disable=E1102
        if status is not None:
            statement = statement.where(Run.status == status)
            count_statement = count_statement.where(Run.status == status)
        total = int(self.session.scalar(count_statement) or 0)
        runs = list(self.session.scalars(
            statement.order_by(Run.created_at.desc(), Run.id)
            .offset(offset)
            .limit(limit)
        ))
        return RunPage(
            items=[RunDetails.model_validate(run) for run in runs],
            total=total,
            limit=limit,
            offset=offset,
        )

    def cancel(self, run_id: UUID) -> Run:
        """Annule uniquement un run encore en attente."""
        return self._transition(
            run_id, "pending", "Seul un run en attente peut être annulé.",
            status="failed", error={
                "code": "cancelled",
                "message": "Le run a été annulé avant son exécution.",
            },
        )

    def retry(self, run_id: UUID) -> Run:
        """Remet en attente un run échoué."""
        return self._transition(
            run_id, "failed", "Seul un run échoué peut être relancé.",
            require_usable_model=True,
            status="pending", error=None, left_silver_id=None, right_silver_id=None, results=None,
        )

    def _transition(
        self, run_id: UUID, expected: str, message: str, *,
        require_usable_model: bool = False, **values: object,
    ) -> Run:
        try:
            statement = update(Run).where(Run.id == run_id, Run.status == expected)
            if require_usable_model:
                statement = statement.where(
                    select(ModelVersion.model_id).where(
                        ModelVersion.model_id == Run.model_id,
                        ModelVersion.version == Run.model_version,
                        ModelVersion.archived.is_(False),
                        ModelVersion.status != "DRAFT",
                    ).exists()
                )
            run = self.session.scalars(
                statement.values(**values).returning(Run),
                execution_options={"populate_existing": True},
            ).one_or_none()
            if run is None:
                existing = self.get(run_id)
                if require_usable_model and existing.status == expected:
                    self._ensure_usable_model(self._model(
                        existing.model_id, existing.model_version
                    ))
                raise RunStateError(message)
            self.session.commit()
        except (SQLAlchemyError, RunReferenceError, RunStateError):
            self.session.rollback()
            raise
        return run

    def fail_interrupted(self) -> None:
        """Marque les traitements interrompus une fois le worker exclusif démarré."""
        self.session.execute(
            update(Run).where(Run.status == "running").values(
                status="failed",
                error={"code": "interrupted", "message": "Le worker a été interrompu."},
            )
        )
        self.session.commit()

    def claim_next(self) -> UUID | None:
        """Réclame atomiquement le premier run en attente avant tout calcul."""
        next_id = (
            select(Run.id)
            .where(Run.status == "pending")
            .order_by(Run.created_at, Run.id)
            .limit(1)
            .scalar_subquery()
        )
        run_id = self.session.execute(
            update(Run)
            .where(Run.id == next_id, Run.status == "pending")
            .values(status="running")
            .returning(Run.id)
        ).scalar_one_or_none()
        self.session.commit()
        return run_id

    def execute(self, run_id: UUID) -> None:
        """Prépare les Silver et publie le résultat d'un run déjà réclamé."""
        run = self.get(run_id)
        if run.status != "running":
            raise ValueError("Le run doit être en cours pour être exécuté.")
        try:
            self._complete(run)
        except RunTransformationError as error:
            self._fail(run_id, "transformation_failed", str(error))
        except CandidateLimitError as error:
            self._fail(run_id, "candidate_limit_exceeded", str(error))
        except ReconciliationError as error:
            self._fail(run_id, "reconciliation_failed", str(error))
        except SQLAlchemyError:
            logger.exception("Échec du stockage du run %s.", run_id)
            self._fail(run_id, "run_persistence_failed", "Impossible d'enregistrer le run.")

    def _complete(self, run: Run) -> None:
        left = self._get_bronze(run.left_bronze_id, Side.LEFT)
        right = self._get_bronze(run.right_bronze_id, Side.RIGHT)
        document, left_data, right_data = self._transform_pair(run.model_snapshot, left, right)
        candidates, diagnostics = Reconciler(
            document, left_data, right_data
        ).run_with_diagnostics(max_candidates=None if run.force else DEFAULT_MAX_CANDIDATES)
        decisions = [RunDecision.model_validate(item) for item in candidates]
        below_threshold = [RunDecision.model_validate(item) for item in diagnostics]
        results = self._build_results(left, right, decisions, below_threshold)
        left_silver, right_silver = self._save_silver_pair(
            (run.model_id, run.model_version), (left.id, right.id), (left_data, right_data)
        )
        run.complete(left_silver.id, right_silver.id, results)
        self.session.commit()

    @staticmethod
    def _build_results(
        left: Bronze,
        right: Bronze,
        decisions: list[RunDecision],
        below_threshold: list[RunDecision],
    ) -> RunResults:
        left_operations = [
            RunOperation(line=index, data=row) for index, row in enumerate(left.data, 1)
        ]
        right_operations = [
            RunOperation(line=index, data=row) for index, row in enumerate(right.data, 1)
        ]
        matched_left: set[int] = set()
        matched_right: set[int] = set()
        for decision in [*decisions, *below_threshold]:
            decision.left_operations = [left_operations[index - 1] for index in decision.left]
            decision.right_operations = [right_operations[index - 1] for index in decision.right]
            if decision.status == "match":
                matched_left.update(decision.left)
                matched_right.update(decision.right)
        matches = sum(item.status == "match" for item in decisions)
        return RunResults(
            decisions=decisions,
            matches=matches,
            ambiguous=len(decisions) - matches,
            unmatched_left=[item for item in left_operations if item.line not in matched_left],
            unmatched_right=[item for item in right_operations if item.line not in matched_right],
            below_threshold=below_threshold,
        )

    def _fail(self, run_id: UUID, code: str, message: str) -> None:
        self.session.rollback()
        self.get(run_id).fail(code, message)
        self.session.commit()

    def _model(self, model_id: str, version: str) -> ModelVersion:
        model = self.session.get(ModelVersion, (model_id, version))
        if model is None:
            raise RunReferenceError("Version de modèle introuvable.")
        return model

    @staticmethod
    def _ensure_usable_model(model: ModelVersion) -> None:
        if model.archived:
            raise RunReferenceError("Une version archivée ne peut pas être utilisée pour un run.")
        if model.status == "DRAFT":
            raise RunReferenceError("Une version DRAFT ne peut pas être utilisée pour un run.")

    def _latest_active_model(self, model_id: str) -> ModelVersion:
        versions = self.session.scalars(
            select(ModelVersion).where(
                ModelVersion.model_id == model_id,
                ModelVersion.archived.is_(False),
                ModelVersion.status != "DRAFT",
            )
        )
        latest = max(versions, key=lambda version: version_key(version.version), default=None)
        if latest is None:
            raise RunReferenceError("Aucune version utilisable non archivée pour ce modèle.")
        return latest

    def _get_bronze(self, bronze_id: UUID, side: Side) -> Bronze:
        bronze = self.session.get(Bronze, bronze_id)
        if bronze is None:
            raise RunReferenceError(f"Bronze {side.value} introuvable.")
        return bronze

    def _bronze(self, source: RunSource, side: Side) -> Bronze:
        """Récupère ou crée l'enregistrement Bronze d'un côté du run.

        :param source: Référence ou données fournies pour ce côté.
        :type source: RunSource
        :param side: Côté de la source dans le rapprochement.
        :type side: Side

        :returns: Enregistrement Bronze existant ou nouvellement créé.
        :rtype: Bronze

        :raises RunReferenceError: Si les données ou la référence sont introuvables.
        """
        if source.bronze_id is not None:
            return self._get_bronze(source.bronze_id, side)
        if source.data is None:
            raise RunReferenceError(f"Données {side.value} absentes.")
        encoded = json.dumps(
            source.data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        digest = hashlib.sha256(encoded).hexdigest()
        self.session.execute(
            insert(Bronze)
            .values(side=side.value, source_sha256=digest, data=source.data)
            .on_conflict_do_nothing(index_elements=["source_sha256"])
        )
        return self.session.execute(
            select(Bronze).where(Bronze.source_sha256 == digest)
        ).scalar_one()

    def prepare(self, request: TransformRequest) -> TransformResult:
        """Persiste Bronze puis transforme et persiste les deux jeux Silver.

        :param request: Références du modèle et données des deux côtés
        :type request: TransformRequest
        :returns: Identifiants et données des jeux préparés
        :rtype: TransformResult
        :raises RunReferenceError: Si une référence est introuvable
        :raises RunTransformationError: Si une transformation échoue après création de Bronze
        :raises RunPersistenceError: Si les jeux Silver ne peuvent pas être enregistrés
        """
        model = self._model(request.model_id, request.model_version)
        self._ensure_usable_model(model)
        try:
            left = self._bronze(request.left, Side.LEFT)
            right = self._bronze(request.right, Side.RIGHT)
            left_id, right_id = left.id, right.id
            self.session.commit()
        except (SQLAlchemyError, ValueError):
            self.session.rollback()
            raise

        try:
            _, left_data, right_data = self._transform_pair(model.to_document(), left, right)
        except RunTransformationError:
            self.session.rollback()
            raise

        try:
            left_silver, right_silver = self._save_silver_pair(
                (request.model_id, request.model_version), (left_id, right_id),
                (left_data, right_data),
            )
            self.session.commit()
        except SQLAlchemyError as error:
            self.session.rollback()
            logger.exception("Échec de l'enregistrement des jeux Silver.")
            raise RunPersistenceError(left_id, right_id) from error
        return TransformResult(
            left=TransformSideResult(
                bronze_id=left_id,
                silver_id=left_silver.id,
                data=left_data,
            ),
            right=TransformSideResult(
                bronze_id=right_id,
                silver_id=right_silver.id,
                data=right_data,
            ),
        )

    @staticmethod
    def _transform_pair(
        snapshot: dict[str, Any], left: Bronze, right: Bronze
    ) -> tuple[ModelDocument, Dataset, Dataset]:
        try:
            document = ModelDocument.model_validate(snapshot)
            return (
                document,
                DatasetTransformer(left.data, document, "left").transform(),
                DatasetTransformer(right.data, document, "right").transform(),
            )
        except ValueError as error:
            raise RunTransformationError(str(error), left.id, right.id) from error

    def _save_silver_pair(
        self, model_key: tuple[str, str], bronze_ids: tuple[UUID, UUID],
        datasets: tuple[Dataset, Dataset],
    ) -> tuple[Silver, Silver]:
        model_id, model_version = model_key
        left, right = (
            Silver(
                bronze_id=bronze_id, model_id=model_id, model_version=model_version,
                side=side.value, data=data,
            )
            for side, bronze_id, data in zip((Side.LEFT, Side.RIGHT), bronze_ids, datasets)
        )
        self.session.add_all([left, right])
        self.session.flush()
        return left, right

    def audit(self, bronze_id: UUID) -> BronzeAudit:
        """Trace les transformations des jeux Silver associés à un Bronze.

        :param bronze_id: Identifiant du jeu Bronze à auditer.
        :type bronze_id: UUID
        :returns: Métadonnées du Bronze et traces par jeu Silver.
        :rtype: BronzeAudit
        :raises RunReferenceError: Si le Bronze ou son modèle est introuvable.
        :raises RunTransformationError: Si une transformation ne peut pas être rejouée.
        """
        bronze = self.session.get(Bronze, bronze_id)
        if bronze is None:
            raise RunReferenceError("Bronze introuvable.")

        silvers = list(self.session.scalars(
            select(Silver) \
                .where(Silver.bronze_id == bronze_id) \
                .order_by(Silver.created_at, Silver.id)
        ))
        snapshots = dict(self.session.execute(
            select(Run.left_silver_id, Run.model_snapshot)
            .where(Run.left_silver_id.in_([silver.id for silver in silvers]))
            .union_all(
                select(Run.right_silver_id, Run.model_snapshot)
                .where(Run.right_silver_id.in_([silver.id for silver in silvers]))
            )
        ).all())
        audits: list[SilverAudit] = []
        for silver in silvers:
            snapshot = snapshots.get(silver.id)
            if snapshot is None:
                snapshot = self._model(silver.model_id, silver.model_version).to_document()
            try:
                document = ModelDocument.model_validate(snapshot)
                audit = DatasetTransformer(bronze.data, document, silver.side).audit()
                rows = [AuditRow.model_validate(row) for row in audit["rows"]]
            except ValueError as error:
                raise RunTransformationError(str(error), bronze.id, bronze.id) from error
            audits.append(SilverAudit(
                silver_id=silver.id, model_id=silver.model_id, model_version=silver.model_version,
                side=Side(silver.side).value,
                matches_silver=[row.output for row in rows] == silver.data, rows=rows,
            ))
        return BronzeAudit(bronze_id=bronze.id, side=Side(bronze.side).value, audits=audits)
