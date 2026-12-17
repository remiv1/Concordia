"""Préparation et persistance des jeux de données d'un run."""
from __future__ import annotations

import hashlib
import json
import logging
from uuid import UUID
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from functions.transformation.dataset import DatasetTransformer
from models.contracts.input import Side
from models.contracts.model import ModelDocument
from models.contracts.run import RunSource, TransformRequest, TransformResult, TransformSideResult
from models.database.bronze import Bronze
from models.database.model import ModelVersion
from models.database.silver import Silver

logger = logging.getLogger(__name__)


class RunReferenceError(ValueError):
    """Une référence du run est introuvable."""


class RunTransformationError(ValueError):
    """Une transformation a échoué après persistance des jeux Bronze."""

    def __init__(self, message: str, left_id: UUID, right_id: UUID) -> None:
        super().__init__(message)
        self.left_id = left_id
        self.right_id = right_id


class RunPersistenceError(RuntimeError):
    """Les jeux Silver n'ont pas pu être enregistrés."""

    def __init__(self, left_id: UUID, right_id: UUID) -> None:
        super().__init__("Impossible d'enregistrer les jeux Silver.")
        self.left_id = left_id
        self.right_id = right_id


class RunRepository:
    """Prépare et enregistre les données des deux côtés."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _bronze(self, source: RunSource, side: Side) -> Bronze:
        if source.bronze_id is not None:
            bronze = self.session.get(Bronze, source.bronze_id)
            if bronze is None:
                raise RunReferenceError(f"Bronze {side.value} introuvable.")
            return bronze
        if source.data is None:
            raise RunReferenceError(f"Données {side.value} absentes.")
        encoded = json.dumps(
            source.data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        digest = hashlib.sha256(encoded).hexdigest()
        self.session.execute(
            insert(Bronze)
            .values(side=side.value, source_sha256=digest, data=source.data)
            .on_conflict_do_nothing(index_elements=["source_sha256"])
        )
        return self.session.execute(
            select(Bronze).where(Bronze.source_sha256 == digest)
        ).scalar_one()

    def prepare(self, request: TransformRequest) -> TransformResult:
        """Persiste Bronze puis transforme et persiste les deux jeux Silver.

        :param request: Références du modèle et données des deux côtés
        :type request: TransformRequest
        :returns: Identifiants et données des jeux préparés
        :rtype: TransformResult
        :raises RunReferenceError: Si une référence est introuvable
        :raises RunTransformationError: Si une transformation échoue après création de Bronze
        :raises RunPersistenceError: Si les jeux Silver ne peuvent pas être enregistrés
        """
        model = self.session.get(ModelVersion, (request.model_id, request.model_version))
        if model is None:
            raise RunReferenceError("Version de modèle introuvable.")
        try:
            left = self._bronze(request.left, Side.LEFT)
            right = self._bronze(request.right, Side.RIGHT)
            left_id, right_id = left.id, right.id
            self.session.commit()
        except (SQLAlchemyError, ValueError):
            self.session.rollback()
            raise

        try:
            document = ModelDocument.model_validate(model.to_document())
            left_data = DatasetTransformer(left.data, document, "left").transform()
            right_data = DatasetTransformer(right.data, document, "right").transform()
        except ValueError as error:
            self.session.rollback()
            raise RunTransformationError(str(error), left_id, right_id) from error

        left_silver = Silver(
            bronze_id=left_id,
            model_id=request.model_id,
            model_version=request.model_version,
            side="left",
            data=left_data,
        )
        right_silver = Silver(
            bronze_id=right_id,
            model_id=request.model_id,
            model_version=request.model_version,
            side="right",
            data=right_data,
        )
        try:
            self.session.add_all([left_silver, right_silver])
            self.session.commit()
        except SQLAlchemyError as error:
            self.session.rollback()
            logger.exception("Échec de l'enregistrement des jeux Silver.")
            raise RunPersistenceError(left_id, right_id) from error
        return TransformResult(
            left=TransformSideResult(
                bronze_id=left_id,
                silver_id=left_silver.id,
                data=left_data,
            ),
            right=TransformSideResult(
                bronze_id=right_id,
                silver_id=right_silver.id,
                data=right_data,
            ),
        )

    def audit(self, bronze_id: str) -> dict[str, Any]:
        """Permet de faire un audit d'un enregistrement Bronze."""
        raise NotImplementedError("Méthode d'audit non implémentée.")
