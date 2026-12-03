"""Module pour la gestion des inputs dans le dépôt."""
from __future__ import annotations

from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from models.contracts.input import Input as ContractInput, InputReturn, Side
from models.database.input import Input as DBInput
from functions.normalize import convert_input


class InputRepository:
    """Classe pour la gestion des inputs dans le dépôt."""

    def __init__(self, session: Session):
        self.session = session
        self.return_data: InputReturn
        self.data: DBInput

    def add(self, api_input: ContractInput):
        """Ajoute un input au dépôt.

        :param api_input: L'input à ajouter
        :type api_input: ContractInput
        """
        raw_data = api_input.data
        dataset = convert_input(
            data=raw_data,
            format_file=api_input.metadata.format_file
        )
        data = DBInput.from_dataset(
            dataset,
            side=api_input.metadata.side,
        )
        self.data = data
        self.session.add(data)

    def commit(self):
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
        except SQLAlchemyError as e:
            self.session.rollback()
            raise e
        except ValueError as e:
            self.session.rollback()
            raise e
