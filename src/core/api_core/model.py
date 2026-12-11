"""Routes de création et de consultation des modèles."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from conf.api import SessionDep
from models.contracts.model import ModelDocument
from repositories.model import ModelAlreadyExistsError, ModelRepository

router = APIRouter(prefix="/model", tags=["model"])


@router.post("/validate")
def validate_model(_document: ModelDocument) -> dict[str, bool]:
    """Valide le document sans consulter ni modifier les modèles enregistrés."""
    return {"valid": True}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_model(
    document: ModelDocument,
    session: SessionDep,
    dry_run: bool = False,
) -> dict[str, str | bool]:
    """Crée un modèle ou simule sa création."""
    try:
        model_id = ModelRepository(session).create(document, dry_run=dry_run)
    except ModelAlreadyExistsError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {"id": model_id, "dry_run": dry_run}


@router.get("")
def list_models(session: SessionDep) -> list[dict[str, str | bool]]:
    """Liste les modèles enregistrés et leurs métadonnées principales."""
    return [
        {
            "id": model.model_id,
            "name": model.name,
            "version": model.version,
            "status": model.status,
            "archived": model.archived,
        }
        for model in ModelRepository(session).list_models()
    ]
