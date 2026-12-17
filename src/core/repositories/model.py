"""Gestion de la persistance des modèles."""
from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from models.contracts.model import ModelDocument
from models.database.model import Model, ModelVersion


class ModelAlreadyExistsError(ValueError):
    """Un modèle porte déjà cet identifiant."""


class ModelRepository:
    """Accès aux modèles enregistrés."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_models(self) -> list[ModelVersion]:
        """Retourne les versions enregistrées triées par identifiant."""
        return list(
            self.session.scalars(select(ModelVersion)
                .order_by(ModelVersion.model_id, ModelVersion.version)
            )
        )

    def get(self, model_id: str) -> Model | None:
        """Retourne le modèle associé à son identifiant."""
        return self.session.get(Model, model_id)

    def create(self, document: ModelDocument, dry_run: bool = False) -> str:
        """Crée un modèle ou simule sa création sans persistance."""
        model_id = document.model.id or str(uuid4())
        data = document.model_dump(mode="json", exclude={"model"})
        info = document.model
        metadata = info.metadata
        try:
            if self.session.get(Model, model_id) is not None:
                raise ModelAlreadyExistsError(
                    f"Le modèle '{model_id}' existe déjà ; utilisez update."
                )
            self.session.add(Model(id=model_id))
            self.session.flush()
            self.session.add(
                ModelVersion(
                    model_id=model_id,
                    version=info.version,
                    name=info.name,
                    description=info.description,
                    status=info.status,
                    archived=info.archived,
                    manager=metadata.manager,
                    author=metadata.author,
                    created_at=metadata.created_at,
                    updated_at=metadata.updated_at,
                    document=data,
                )
            )
            self.session.flush()
            if dry_run:
                self.session.rollback()
            else:
                self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            if self.session.get(Model, model_id) is not None:
                raise ModelAlreadyExistsError(
                    f"Le modèle '{model_id}' existe déjà ; utilisez update."
                ) from error
            raise
        except (SQLAlchemyError, ModelAlreadyExistsError):
            self.session.rollback()
            raise
        return model_id
