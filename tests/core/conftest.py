"""Conftest for core tests."""
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from conf.database import enable_foreign_keys
from models.contracts.input import Input as ContractInput, InputMetadata, Side
from models.database.bronze import Bronze as DBBronze

type InputFactory = Callable[[Side, bytes], ContractInput]


@pytest.fixture(name="sqlite_engine")
def sqlite_engine_fixture() -> Iterator[Engine]:
    """Fournit une base SQLite en mémoire avec clés étrangères actives."""
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(engine, "connect", enable_foreign_keys)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(sqlite_engine: Engine) -> Iterator[Session]:
    """Fournit une session SQLite isolée pour les tests du core."""
    DBBronze.__table__.create(sqlite_engine) # type: ignore
    with sessionmaker(bind=sqlite_engine, expire_on_commit=False)() as session:
        yield session
    DBBronze.__table__.drop(sqlite_engine) # type: ignore


@pytest.fixture(name="make_input")
def make_input_fixture() -> InputFactory:
    """Construit un import JSON valide pour le côté demandé."""
    def build(side: Side, data: bytes) -> ContractInput:
        return ContractInput(
            metadata=InputMetadata(side=side, format_file="json", source_sha256="a" * 64),
            data=data,
        )
    return build
