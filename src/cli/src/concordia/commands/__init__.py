"""Gestion des commandes pour la CLI Concordia."""
from __future__ import annotations

from .config import config_app
from .health import health_app
from .model import model_app
from .ports import ports_app

__all__ = [
    "config_app",
    "health_app",
    "model_app",
    "ports_app",
]
