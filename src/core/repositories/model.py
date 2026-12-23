"""Gestion de la persistance des modèles.

Les erreurs métier associées sont :class:`ModelAlreadyExistsError`,
:class:`ModelNotFoundError` et :class:`ModelUpdateError`.

.. errorclass::
    - `ModelAlreadyExistsError`: Un modèle porte déjà cet identifiant.
    - `ModelNotFoundError`: Le modèle demandé n'existe pas.
    - `ModelUpdateError`: La mise à jour ne respecte pas les règles métier.

.. class::
    - `ModelRepository`: Accède aux modèles et gère leurs versions persistées.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import json
from uuid import UUID, uuid4
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from models.contracts.model import (
    ModelDocument,
    StatusTransitionKind,
    validate_status_transition,
)
from models.database.model import Model, ModelVersion, version_key
from models.database.ai_proposal import AIModelProposal


class ModelAlreadyExistsError(ValueError):
    """Un modèle porte déjà cet identifiant."""


class ModelNotFoundError(ValueError):
    """Le modèle demandé n'existe pas."""


class ModelUpdateError(ValueError):
    """La mise à jour ne respecte pas les règles métier."""


def _version_values(document: ModelDocument) -> dict[str, Any]:
    """Extrait les valeurs persistées d'une version de modèle.

    :param document: Document validé de la version à enregistrer.
    :type document: ModelDocument

    :returns: Attributs ORM correspondant aux métadonnées et au contenu.
    :rtype: dict[str, Any]
    """
    info = document.model
    metadata = info.metadata
    return {
        "name": info.name,
        "description": info.description,
        "status": info.status,
        "archived": info.archived,
        "manager": metadata.manager,
        "author": metadata.author,
        "created_at": metadata.created_at,
        "updated_at": metadata.updated_at,
        "document": document.model_dump(mode="json", exclude={"model"}),
    }


def _validate_same_version(current: ModelVersion, document: ModelDocument) -> None:
    if current.status == "AUTONOMOUS":
        saved = current.to_document()
        incoming = document.model_dump(mode="json")
        incoming["model"]["archived"] = current.archived
        if json.dumps(saved, sort_keys=True) != json.dumps(incoming, sort_keys=True):
            raise ModelUpdateError("Une version AUTONOMOUS ne peut pas être modifiée.")
        if current.archived and not document.model.archived:
            raise ModelUpdateError("Une version archivée ne peut pas être désarchivée.")
        return
    if current.archived:
        raise ModelUpdateError("Une version archivée ne peut pas être modifiée.")
    try:
        validate_status_transition(current.status, document.model.status, "same")
    except ValueError as error:
        raise ModelUpdateError(str(error)) from error


def _is_new_version(current: ModelVersion, document: ModelDocument) -> bool:
    """Vérifie si le document constitue une transition vers une nouvelle version.

    :param current: Dernière version actuellement enregistrée.
    :type current: ModelVersion
    :param document: Document décrivant la version souhaitée.
    :type document: ModelDocument

    :returns: ``True`` si une nouvelle version doit être créée.
    :rtype: bool

    :raises ModelUpdateError: Si la transition de version ou de statut est interdite.
    """
    info = document.model
    old = version_key(current.version)
    new = version_key(info.version)
    if new == old:
        _validate_same_version(current, document)
        return False
    minor = (old[0], old[1], old[2] + 1)
    major = (old[0], old[1] + 1, 0)
    version = (old[0] + 1, 0, 0)
    if new not in (minor, major, version):
        raise ModelUpdateError("L'incrément de version est invalide.")
    if info.archived:
        raise ModelUpdateError("Une nouvelle version ne peut pas être archivée.")
    kind: StatusTransitionKind
    if new == minor:
        kind = "minor"
    elif new == major:
        kind = "major"
    else:
        kind = "version"
    try:
        validate_status_transition(current.status, info.status, kind)
    except ValueError as error:
        raise ModelUpdateError(str(error)) from error
    return True


class ModelRepository:
    """Accès aux modèles enregistrés.

    .. methods::
        - `list_models`: Liste les versions enregistrées.
        - `get`: Récupère un modèle par son identifiant.
        - `create`: Crée un modèle ou simule sa création.
        - `update`: Met à jour une version ou crée sa successeure.
    """

    def __init__(self, session: Session) -> None:
        """Initialise le dépôt avec la session de base de données.

        :param session: Session SQLAlchemy utilisée pour les opérations.
        :type session: Session
        """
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
        info = document.model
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
                    **_version_values(document),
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

    def update(
        self,
        document: ModelDocument,
        dry_run: bool = False,
        base_version: str | None = None,
        proposal_id: UUID | None = None,
    ) -> str:
        """Met à jour la dernière version ou crée sa successeure.

        Args:
            document: Document décrivant la version souhaitée.
            dry_run: Annule les modifications après vérification.
            base_version: Dernière version attendue pour créer une successeure.
            proposal_id: Proposition à appliquer avec la nouvelle version.

        Returns:
            Identifiant du modèle.

        Raises:
            ModelNotFoundError: Si le modèle n'existe pas.
            ModelUpdateError: Si la transition est interdite.
        """
        model_id = document.model.id
        if model_id is None:
            raise ModelUpdateError("L'identifiant du modèle est obligatoire.")
        try:
            current = self._current_version_for_update(model_id)
            proposal = self._validate_update(current, document, base_version, proposal_id)
            self._apply_update(current, document, model_id)
            if proposal is not None:
                proposal.status = "applied"
            self.session.flush()
            if dry_run:
                self.session.rollback()
            else:
                self.session.commit()
        except (SQLAlchemyError, ModelNotFoundError, ModelUpdateError):
            self.session.rollback()
            raise
        return model_id

    def _current_version_for_update(self, model_id: str) -> ModelVersion:
        # Le verrou d'écriture SQLite protège la lecture et la transition concurrente.
        locked = cast(CursorResult[Any], self.session.execute(
            update(Model).where(Model.id == model_id).values(id=Model.id)
        ))
        if locked.rowcount == 0:
            raise ModelNotFoundError("Modèle introuvable.")
        versions = list(self.session.scalars(
            select(ModelVersion).where(ModelVersion.model_id == model_id)
        ))
        if not versions:
            raise ModelUpdateError("Le modèle ne possède aucune version.")
        return max(versions, key=lambda item: version_key(item.version))

    def _validate_update(
        self,
        current: ModelVersion,
        document: ModelDocument,
        base_version: str | None,
        proposal_id: UUID | None,
    ) -> AIModelProposal | None:
        proposal = None
        if proposal_id is not None:
            proposal = self.session.get(AIModelProposal, proposal_id)
            if (
                proposal is None or proposal.model_id != document.model.id
                or proposal.status != "pending" or base_version != proposal.base_version
                or current.to_document() != proposal.base_document
            ):
                raise ModelUpdateError(
                    "La proposition ou son modèle de départ a changé. Actualisez la page."
                )
        if base_version is not None:
            if current.version != base_version:
                raise ModelUpdateError(
                    "La version de départ n'est plus la dernière. Ouvrez à nouveau le modèle."
                )
            if document.model.version == base_version:
                raise ModelUpdateError("Choisissez une nouvelle version.")
        return proposal

    def _apply_update(
        self, current: ModelVersion, document: ModelDocument, model_id: str,
    ) -> None:
        if _is_new_version(current, document):
            current.archived = True
            self.session.add(ModelVersion(
                model_id=model_id, version=document.model.version, **_version_values(document)
            ))
        else:
            for key, value in _version_values(document).items():
                setattr(current, key, value)
