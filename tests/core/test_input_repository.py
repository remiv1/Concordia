"""Tests du repository input."""
from pathlib import Path

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from models.contracts.input import Input as ContractInput, InputMetadata, Side
from models.database.input import Input as DBInput
from repositories.input import InputRepository

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _contract_input(side: Side) -> ContractInput:
    return ContractInput(
        metadata=InputMetadata(
            side=side,
            format_file="json",
            source_sha256="a" * 64,
        ),
        data=(FIXTURES_DIR / "input.json").read_bytes(),
    )


def test_repository_add_and_commit_persists_input(db_session: Session) -> None:
    """Vérifie l'insertion et les données de retour du repository."""
    repository = InputRepository(db_session)
    repository.add(_contract_input(Side.RIGHT))
    repository.commit()

    stored = db_session.scalar(select(DBInput))
    assert stored is not None
    assert stored.side == Side.RIGHT.value
    assert stored.data == [
        {"code": " A-1 ", "amount": 125, "description": " alpha "}
    ]
    assert repository.return_data.id == stored.id
    assert repository.return_data.side == Side.RIGHT
    assert repository.return_data.created_at is not None


def test_repository_rolls_back_after_sqlalchemy_error(db_session: Session) -> None:
    """Vérifie le rollback et la propagation d'une erreur SQLAlchemy."""
    repository = InputRepository(db_session)

    def fail_before_commit(_session: Session) -> None:
        raise SQLAlchemyError("échec simulé du commit")

    event.listen(db_session, "before_commit", fail_before_commit)
    try:
        repository.add(_contract_input(Side.LEFT))
        with pytest.raises(SQLAlchemyError, match="échec simulé"):
            repository.commit()
    finally:
        event.remove(db_session, "before_commit", fail_before_commit)

    assert not db_session.in_transaction()
    assert db_session.scalar(select(func.count()).select_from(DBInput)) == 0 # pylint: disable=E1102


def test_repository_rolls_back_after_invalid_side(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie le rollback quand le côté n'appartient pas à l'enum Side."""
    repository = InputRepository(db_session)
    rollback_called = False
    original_rollback = db_session.rollback

    def skip_commit() -> None:
        return None

    def track_rollback() -> None:
        nonlocal rollback_called
        rollback_called = True
        original_rollback()

    monkeypatch.setattr(db_session, "commit", skip_commit)
    monkeypatch.setattr(db_session, "rollback", track_rollback)
    repository.add(_contract_input(Side.LEFT))
    repository.data.side = "invalid"

    with pytest.raises(ValueError):
        repository.commit()

    assert rollback_called
    assert not db_session.in_transaction()
