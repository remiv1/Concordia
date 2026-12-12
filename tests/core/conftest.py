"""Conftest for core tests."""
from collections.abc import Iterator
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "src" / "core"))

from models.database.bronze import Bronze as DBBronze # pylint: disable=C0413


@pytest.fixture
def db_session() -> Iterator[Session]:
    """Fournit une session SQLite isolée pour les tests du core."""
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    DBBronze.__table__.create(engine) # type: ignore
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    with session_factory() as session:
        yield session

    DBBronze.__table__.drop(engine) # type: ignore
    engine.dispose()
