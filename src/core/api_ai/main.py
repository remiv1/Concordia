"""Module principal de l'API IA.

.. functions::
    - `get_app`: Construit l'application FastAPI du service IA.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from fastapi import FastAPI

from conf.app import create_app

from .workflows import router


def get_app() -> FastAPI:
    """Construit l'application FastAPI de l'API IA.

    :returns: L'application FastAPI construite
    :rtype: FastAPI
    """
    return create_app("Concordia AI", "ai", routers=(router,))


if __name__ == "__main__":
    get_app()
