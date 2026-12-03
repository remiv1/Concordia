"""Module de configuration de la base de données."""
from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

class Base(DeclarativeBase): # pylint: disable=R0903
    """Classe de base pour les modèles SQLAlchemy."""

engine = create_engine(
    "sqlite:////data/concordia.db",
    connect_args={"check_same_thread": False},
    pool_pre_ping=True,
)
session_factory = sessionmaker(
    bind=engine,
    autoflush=True,
    expire_on_commit=False,
)

def get_session() -> Generator[Session, None, None]:
    """Retourne une session SQLAlchemy scoped."""
    with session_factory() as session:
        yield session
