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

from uuid import uuid4
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from models.contracts.model import MODEL_STATUSES, ModelDocument
from models.database.model import Model, ModelVersion, version_key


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
    old_status = MODEL_STATUSES.index(current.status)
    new_status = MODEL_STATUSES.index(info.status)
    if new == old:
        if current.archived:
            raise ModelUpdateError("Une version archivée ne peut pas être modifiée.")
        if new_status < old_status:
            raise ModelUpdateError("Le statut ne peut pas régresser sur cette version.")
        return False
    minor = (old[0], old[1], old[2] + 1)
    major = (old[0], old[1] + 1, 0)
    version = (old[0] + 1, 0, 0)
    if new not in (minor, major, version):
        raise ModelUpdateError("L'incrément de version est invalide.")
    if info.archived:
        raise ModelUpdateError("Une nouvelle version ne peut pas être archivée.")
    if new == minor and new_status < old_status:
        raise ModelUpdateError("Le statut ne peut pas régresser en version mineure.")
    if new == major and new_status > old_status:
        raise ModelUpdateError("Le statut ne peut pas progresser en version majeure.")
    if new == version and info.status != "DRAFT":
        raise ModelUpdateError("Une nouvelle VERSION doit commencer en DRAFT.")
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

    def update(self, document: ModelDocument, dry_run: bool = False) -> str:
        """Met à jour la dernière version ou crée sa successeure.

        :param document: Document décrivant la version souhaitée
        :type document: ModelDocument
        :param dry_run: Annule les modifications après vérification
        :type dry_run: bool
        :returns: Identifiant du modèle
        :rtype: str
        :raises ModelNotFoundError: Si le modèle n'existe pas
        :raises ModelUpdateError: Si la transition est interdite
        """
        info = document.model
        if info.id is None:
            raise ModelUpdateError("L'identifiant du modèle est obligatoire.")
        try:
            # Le verrou d'écriture SQLite protège la lecture et la transition concurrente.
            locked = cast(CursorResult[Any], self.session.execute(
                update(Model).where(Model.id == info.id).values(id=Model.id)
            ))
            if locked.rowcount == 0:
                raise ModelNotFoundError("Modèle introuvable.")
            versions = list(self.session.scalars(
                select(ModelVersion).where(ModelVersion.model_id == info.id)
            ))
            if not versions:
                raise ModelUpdateError("Le modèle ne possède aucune version.")
            current = max(versions, key=lambda item: version_key(item.version))
            if _is_new_version(current, document):
                current.archived = True
                self.session.add(ModelVersion(
                    model_id=info.id, version=info.version, **_version_values(document)
                ))
            else:
                for key, value in _version_values(document).items():
                    setattr(current, key, value)
            self.session.flush()
            if dry_run:
                self.session.rollback()
            else:
                self.session.commit()
        except (SQLAlchemyError, ModelNotFoundError, ModelUpdateError):
            self.session.rollback()
            raise
        return info.id
