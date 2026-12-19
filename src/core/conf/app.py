"""Fabrique commune des applications FastAPI de Concordia.

.. functions::
    - `lifespan`: Définit le cycle de vie asynchrone de l'application.
    - `create_app`: Construit une application FastAPI avec ses routeurs et sa sécurité.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from collections.abc import AsyncGenerator, Iterable
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.responses import JSONResponse

from security import verify_bearer_token, verify_conf_bearer_token

from .api import build_health_response


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Cycle de vie de l'application : point d'accroche pour l'initialisation et le nettoyage."""
    yield


def create_app(
    title: str,
    api_name: str,
    routers: Iterable[APIRouter] = (),
    special_token: bool = False,
) -> FastAPI:
    """Construit une application FastAPI protégée par jeton bearer.

    Toutes les routes sont protégées par :func:`security.verify_bearer_token` (ou
    :func:`security.verify_conf_bearer_token` si ``special_token``), sauf
    ``/health`` qui reste publique pour vérifier l'état de l'application.

    :param title: Titre de l'application
    :type title: str
    :param api_name: Nom de l'API retourné par la route ``/health``
    :type api_name: str
    :param routers: Routeurs métier à monter
    :type routers: Iterable[APIRouter]
    :param special_token: Exige le jeton de configuration au lieu du jeton standard
    :type special_token: bool
    :returns: L'application FastAPI construite
    :rtype: FastAPI
    """
    verify = verify_conf_bearer_token if special_token else verify_bearer_token
    app = FastAPI(
        title=title,
        dependencies=[Depends(verify)],
        lifespan=lifespan,
    )

    @app.get("/health")
    def health() -> JSONResponse:
        """Vérifie l'état de l'application."""
        return build_health_response(api_name, special_token=special_token)

    for router in routers:
        app.include_router(router)
    return app
