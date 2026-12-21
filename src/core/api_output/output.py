"""Téléchargement des exports."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from api_core.run import completed_results
from conf.api import SessionDep
from functions.export import ExportError, serialize_export

router = APIRouter(prefix="/output", tags=["output", "ports"])
MAX_CONTENT_LENGTH = 100 * 1024 * 1024


@router.get("/{run_id}/export")
def export_run(
    run_id: UUID,
    session: SessionDep,
    format_file: Literal["csv", "json", "sql"] = Query(..., alias="format"),
    force: bool = False,
) -> Response:
    """Retourne directement le contenu d'un export après contrôle du run."""
    results = completed_results(session, run_id)
    try:
        content = serialize_export(results, format_file)
    except ExportError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if len(content) > MAX_CONTENT_LENGTH and not force:
        raise HTTPException(
            status_code=413,
            detail="Export supérieur à 100 Mio ; utilisez --force pour le télécharger.",
        )
    media_types = {
        "csv": "text/csv",
        "json": "application/json",
        "sql": "application/sql",
    }
    return Response(content=content, media_type=media_types[format_file])
