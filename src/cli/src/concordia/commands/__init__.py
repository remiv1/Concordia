"""Gestion des commandes pour la CLI Concordia.

.. cli::
    - `concordia config`: Gère la configuration locale.
    - `concordia health`: Vérifie l'état des services.
    - `concordia model`: Gère les modèles de rapprochement.
    - `concordia ports`: Soumet des données aux services.
    - `concordia run`: Lance et consulte les rapprochements.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from .config import config_app
from .health import health_app
from .model import model_app
from .ports import ports_app
from .run import run_app

__all__ = [
    "config_app",
    "health_app",
    "model_app",
    "ports_app",
    "run_app",
]
