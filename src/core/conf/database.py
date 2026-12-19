"""Module de configuration de la base de données.

.. class::
    - `Base`: Classe de base déclarative des modèles SQLAlchemy.

.. functions::
    - `enable_foreign_keys`: Active les contraintes de clés étrangères SQLite.
    - `get_session`: Fournit une session SQLAlchemy pour une requête.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from sqlite3 import Connection
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from sqlalchemy.pool import ConnectionPoolEntry

class Base(DeclarativeBase): # pylint: disable=R0903
    """Classe de base pour les modèles SQLAlchemy."""

engine = create_engine(
    "sqlite:////data/concordia.db",
    connect_args={"check_same_thread": False},
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def enable_foreign_keys(connection: Connection, _record: ConnectionPoolEntry) -> None:
    """Active les contraintes de clés étrangères sur une connexion SQLite."""
    connection.execute("PRAGMA foreign_keys=ON").close()


session_factory = sessionmaker(
    bind=engine,
    autoflush=True,
    expire_on_commit=False,
)

def get_session() -> Generator[Session, None, None]:
    """Retourne une session SQLAlchemy scoped."""
    with session_factory() as session:
        yield session
