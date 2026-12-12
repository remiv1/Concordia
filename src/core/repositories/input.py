"""Module pour la gestion des inputs dans le dépôt."""
from __future__ import annotations

from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from models.contracts.input import Input as ContractInput, InputReturn, Side
from models.database.bronze import Bronze as DBBronze
from functions.normalize import convert_input


class InputRepository:
    """Classe pour la gestion des inputs dans le dépôt."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.return_data: InputReturn
        self.data: DBBronze

    def add(self, api_input: ContractInput) -> None:
        """Ajoute un input au dépôt.

        :param api_input: L'input à ajouter
        :type api_input: ContractInput
        """
        stmt = select(DBBronze).where(
            DBBronze.source_sha256 == api_input.metadata.source_sha256
        )
        existing = self.session.scalar(stmt)
        if existing is not None:
            existing.side = api_input.metadata.side.value
            self.data = existing
            return

        raw_data = api_input.data
        dataset = convert_input(
            data=raw_data,
            format_file=api_input.metadata.format_file
        )
        data = DBBronze.from_dataset(
            dataset,
            side=api_input.metadata.side,
            source_sha256=api_input.metadata.source_sha256,
        )
        self.data = data
        self.session.add(data)

    def commit(self) -> None:
        """Commit les changements dans le dépôt.

        :raises SQLAlchemyError: Si une erreur SQLAlchemy se produit
        :raises ValueError: Si une erreur de valeur se produit
        """
        try:
            self.session.commit()
            self.return_data = InputReturn(
                id=self.data.id,
                side=Side(self.data.side),
            )
        except IntegrityError as error:
            source_sha256 = self.data.source_sha256
            requested_side = self.data.side
            self.session.rollback()
            existing = self.session.scalar(
                select(DBBronze).where(DBBronze.source_sha256 == source_sha256)
            )
            if existing is None:
                raise error
            existing.side = requested_side
            self.data = existing
            try:
                self.session.commit()
            except SQLAlchemyError:
                self.session.rollback()
                raise
            self.return_data = InputReturn(
                id=self.data.id,
                side=Side(self.data.side),
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise
        except ValueError as e:
            self.session.rollback()
            raise e
