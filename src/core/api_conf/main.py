"""Module principal de l'API de configuration.

.. functions::
    - `get_app`: Construit l'application FastAPI du service de configuration.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from fastapi import FastAPI

from conf.app import create_app


def get_app() -> FastAPI:
    """Construit l'application FastAPI de l'API de configuration.

    :returns: L'application FastAPI construite
    :rtype: FastAPI
    """
    return create_app("Concordia Config", "conf", special_token=True)


if __name__ == "__main__":
    get_app()
