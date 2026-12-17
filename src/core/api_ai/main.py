"""Module principal de l'API IA."""
from __future__ import annotations

from fastapi import FastAPI

from conf.app import create_app


def get_app() -> FastAPI:
    """Construit l'application FastAPI de l'API IA.

    :returns: L'application FastAPI construite
    :rtype: FastAPI
    """
    return create_app("Concordia AI", "ai")


if __name__ == "__main__":
    get_app()
