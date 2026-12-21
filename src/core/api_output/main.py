"""Module principal de l'API de sortie.

.. functions::
    - `get_app`: Construit l'application FastAPI du service Output.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from fastapi import FastAPI

from conf.app import create_app

from .output import router as output_router


def get_app() -> FastAPI:
    """Construit l'application FastAPI de l'API de sortie.

    :returns: L'application FastAPI construite
    :rtype: FastAPI
    """
    return create_app("Concordia Output", "output", routers=(output_router,))


if __name__ == "__main__":
    get_app()
