"""Routes de préparation et de suppression des jeux de données."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status

from conf.api import SessionDep
from models.contracts.run import TransformRequest, TransformResult
from models.database.bronze import Bronze
from models.database.silver import Silver
from repositories.run import (
    RunPersistenceError,
    RunReferenceError,
    RunRepository,
    RunTransformationError,
)

router = APIRouter(prefix="/run", tags=["run"])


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


@router.delete("/bronze/{bronze_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bronze(bronze_id: UUID, session: SessionDep) -> Response:
    """Supprime un jeu Bronze sans supprimer ses jeux Silver."""
    bronze = session.get(Bronze, bronze_id)
    if bronze is None:
        raise HTTPException(status_code=404, detail="Bronze introuvable.")
    session.delete(bronze)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/silver/{silver_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_silver(silver_id: UUID, session: SessionDep) -> Response:
    """Supprime explicitement un jeu Silver."""
    silver = session.get(Silver, silver_id)
    if silver is None:
        raise HTTPException(status_code=404, detail="Silver introuvable.")
    session.delete(silver)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
