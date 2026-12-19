"""Module principal de l'API cœur.

.. functions::
    - `get_app`: Construit l'application FastAPI du service Core.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from fastapi import FastAPI

from conf.app import create_app

from .model import router as model_router
from .run import router as run_router


def get_app() -> FastAPI:
    """Construit l'application FastAPI de l'API cœur.

    :returns: L'application FastAPI construite
    :rtype: FastAPI
    """
    return create_app("Concordia Core", "core", routers=(model_router, run_router))


if __name__ == "__main__":
    get_app()
