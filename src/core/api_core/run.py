"""Routes de préparation et de suppression des jeux de données.

.. functions::
    - `transform`: Prépare et persiste les jeux Bronze et Silver d'un run.
    - `delete_bronze`: Supprime un jeu Bronze.
    - `delete_silver`: Supprime un jeu Silver.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from conf.api import SessionDep
from models.contracts.run import (
    BronzeAudit,
    ReviewEvent,
    ReviewRequest,
    RunCreate,
    RunDetails,
    RunPage,
    RunReportSettings,
    RunResults,
    TransformRequest,
    TransformResult,
)
from models.database.bronze import Bronze
from models.database.silver import Silver
from repositories.run import (
    RunPersistenceError,
    RunReferenceError,
    RunRepository,
    RunStateError,
    RunTransformationError,
)

router = APIRouter(prefix="/run", tags=["run"])


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def create_run(request: RunCreate, session: SessionDep, response: Response) -> RunDetails:
    """Inscrit le rapprochement dans la file et retourne son identifiant."""
    try:
        run = RunRepository(session).enqueue(request)
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    response.headers["Location"] = f"/run/{run.id}"
    return RunDetails.model_validate(run)


@router.get("")
def list_runs(
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    run_status: Literal["pending", "running", "completed", "failed"] | None = Query(
        default=None,
        alias="status",
    ),
) -> RunPage:
    """Retourne une page filtrée des runs."""
    return RunRepository(session).list_runs(limit, offset, run_status)


@router.post("/transform", status_code=status.HTTP_201_CREATED)
def transform(request: TransformRequest, session: SessionDep) -> TransformResult:
    """Prépare les jeux gauche et droit et enregistre les résultats Silver."""
    try:
        return RunRepository(session).prepare(request)
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RunTransformationError as error:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "transformation_failed",
                "message": str(error),
                "left_bronze_id": str(error.left_id),
                "right_bronze_id": str(error.right_id),
            },
        ) from error
    except RunPersistenceError as error:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "silver_persistence_failed",
                "message": str(error),
                "left_bronze_id": str(error.left_id),
                "right_bronze_id": str(error.right_id),
            },
        ) from error


@router.get("/bronze/{bronze_id}/audit", responses={
    404: {"description": "Jeu Bronze introuvable."},
    422: {"description": "Identifiant invalide ou transformation impossible à rejouer."},
})
def audit_bronze(bronze_id: UUID, session: SessionDep) -> BronzeAudit:
    """Retourne la trace des transformations associées à un jeu Bronze."""
    try:
        return RunRepository(session).audit(bronze_id)
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RunTransformationError as error:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "transformation_failed",
                "message": str(error),
            },
        ) from error


@router.delete("/bronze/{bronze_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bronze(bronze_id: UUID, session: SessionDep) -> Response:
    """Supprime un jeu Bronze sans supprimer ses jeux Silver."""
    bronze = session.get(Bronze, bronze_id)
    if bronze is None:
        raise HTTPException(status_code=404, detail="Bronze introuvable.")
    session.delete(bronze)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Ce jeu Bronze est référencé par un run."
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/silver/{silver_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_silver(silver_id: UUID, session: SessionDep) -> Response:
    """Supprime explicitement un jeu Silver."""
    silver = session.get(Silver, silver_id)
    if silver is None:
        raise HTTPException(status_code=404, detail="Silver introuvable.")
    session.delete(silver)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Ce jeu Silver est référencé par un run."
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{run_id}/cancel")
def cancel_run(run_id: UUID, session: SessionDep) -> RunDetails:
    """Annule un run qui n'a pas encore commencé."""
    try:
        run = RunRepository(session).cancel(run_id)
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RunStateError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return RunDetails.model_validate(run)


@router.post("/{run_id}/retry")
def retry_run(run_id: UUID, session: SessionDep) -> RunDetails:
    """Remet un run échoué dans la file."""
    try:
        run = RunRepository(session).retry(run_id)
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RunStateError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return RunDetails.model_validate(run)


@router.get("/{run_id}")
def get_run(run_id: UUID, session: SessionDep) -> RunDetails:
    """Consulte l'état et les références d'un run."""
    try:
        return RunDetails.model_validate(RunRepository(session).get(run_id))
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


def completed_results(session: Session, run_id: UUID) -> RunResults:
    """Lit les résultats publiés d'un run terminé.

    :param session: Session de base de données.
    :type session: Session
    :param run_id: Identifiant du run.
    :type run_id: UUID
    :returns: Résultats du run.
    :rtype: RunResults
    :raises HTTPException: 404 si le run est inconnu, 409 s'il n'est pas terminé.
    """
    try:
        run = RunRepository(session).get(run_id)
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    if run.status != "completed":
        raise HTTPException(
            status_code=409, detail={"code": "run_not_completed", "status": run.status}
        )
    return RunRepository(session).results(run)


@router.post("/{run_id}/reviews", status_code=status.HTTP_201_CREATED)
def review_candidate(run_id: UUID, request: ReviewRequest, session: SessionDep) -> ReviewEvent:
    """Enregistre une décision humaine sur une proposition ambiguë."""
    try:
        return RunRepository(session).review(run_id, request)
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RunStateError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/{run_id}/results")
def get_run_results(run_id: UUID, session: SessionDep) -> RunResults:
    """Retourne les résultats uniquement après publication complète."""
    return completed_results(session, run_id)


@router.get("/{run_id}/report-settings")
def get_run_report_settings(run_id: UUID, session: SessionDep) -> RunReportSettings:
    """Retourne la configuration du rapport figée au lancement."""
    try:
        run = RunRepository(session).get(run_id)
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return RunReportSettings(
        model_status=run.model_snapshot["model"]["status"],
        test_report=run.model_snapshot["test_report"],
        rule_ids=[rule["id"] for rule in run.model_snapshot["rules"]],
    )


@router.get("/{run_id}/model-snapshot")
def get_run_model_snapshot(run_id: UUID, session: SessionDep) -> dict[str, Any]:
    """Retourne le modèle figé au lancement, même si sa version a évolué."""
    try:
        return RunRepository(session).get(run_id).model_snapshot
    except RunReferenceError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
