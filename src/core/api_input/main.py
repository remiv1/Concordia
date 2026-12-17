"""Module principal de l'API d'entrée."""
from __future__ import annotations

from fastapi import FastAPI

from conf.app import create_app

from .input import router as input_router


def get_app() -> FastAPI:
    """Construit l'application FastAPI de l'API d'entrée.

    :returns: L'application FastAPI construite
    :rtype: FastAPI
    """
    return create_app("Concordia Input", "input", routers=(input_router,))


if __name__ == "__main__":
    get_app()
