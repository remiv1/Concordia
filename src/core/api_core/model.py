"""Routes de création et de consultation des modèles.

.. functions::
    - `validate_model`: Valide un document de modèle sans le persister.
    - `create_model`: Crée un modèle à partir d'un document validé.
    - `update_model`: Met à jour un modèle ou crée une version successeur.
    - `list_models`: Liste les versions enregistrées et leurs métadonnées.
    - `get_model`: Récupère le document d'un modèle et ses versions disponibles.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from conf.api import SessionDep
from functions.catalog import OperationCatalog, catalog
from functions.validate_model import ModelValidator
from models.contracts.model import ModelDocument
from repositories.model import (
    ModelAlreadyExistsError, ModelNotFoundError, ModelRepository, ModelUpdateError,
)

router = APIRouter(prefix="/model", tags=["model"])


@router.get("/operations")
def list_operations() -> OperationCatalog:
    """Expose les opérations et les paramètres disponibles dans l'éditeur."""
    return catalog()


@router.post("/validate")
def validate_model(document: dict[str, Any]) -> dict[str, bool]:
    """Valide le document sans consulter ni modifier les modèles enregistrés."""
    errors = ModelValidator().validate(document)
    if errors:
        raise HTTPException(status_code=422, detail=errors)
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


@router.put("")
def update_model(
    document: ModelDocument,
    session: SessionDep,
    dry_run: bool = False,
    base_version: str | None = None,
    proposal_id: UUID | None = None,
) -> dict[str, str | bool]:
    """Met à jour un modèle ou simule sa mise à jour."""
    if document.model.id is None:
        raise HTTPException(status_code=422, detail="L'identifiant du modèle est obligatoire.")
    try:
        model_id = ModelRepository(session).update(
            document, dry_run=dry_run, base_version=base_version, proposal_id=proposal_id,
        )
    except ModelNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ModelUpdateError as error:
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


@router.get("/{model_id:path}")
def get_model(
    model_id: str, session: SessionDep, version: str | None = None
) -> dict[str, Any]:
    """Retourne le document demandé et les versions disponibles."""
    model = ModelRepository(session).get(model_id)
    if model is None:
        raise HTTPException(status_code=404, detail="Modèle introuvable.")
    try:
        document = model.to_document(version)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Version du modèle introuvable.") from error
    return {"versions": [item.version for item in model.versions], "document": document}
