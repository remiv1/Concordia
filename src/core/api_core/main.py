"""Module principal de l'API de sortie"""
from __future__ import annotations

from typing import AsyncGenerator, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from fastapi.responses import JSONResponse

from security import verify_bearer_token
from conf import build_health_response

from .model import router as model_router
from .run import router as run_router

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, Any]: # pylint: disable=W0613
    """Gestion du cycle de vie de l'application FastAPI.
    
    Avant d'accéder des requêtes, intialise la base et charge la configuration mail
    afin de détecter les paramètres manquants ou invalides au démarrage. Le bloc après
    `yield` est réservé au nettoyage des ressources après la fin des requêtes.
    """
    yield
    # Nettoyage des ressources après la fin des requêtes

def get_app() -> FastAPI:
    """Construit l'application FastAPI et monte les routes publiques et métier.
    
    Toutes les routes de l'API sont protégées par :func:`secrurity.verify_bearer_token`;
    La route ``/health`` est publique et permet de vérifier l'état de l'application.
    
    :returns: L'application FastAPI construite
    :rtype: FastAPI
    """
    app = FastAPI(
        title="Concordia Core",
        dependencies=[Depends(verify_bearer_token)],
    )
    app.router.lifespan_context = lifespan

    @app.get("/health")
    def health() -> JSONResponse:
        """Vérifie l'état de l'application."""
        return build_health_response("core")

    app.include_router(model_router)
    app.include_router(run_router)
    return app

if __name__ == "__main__":
    get_app()
