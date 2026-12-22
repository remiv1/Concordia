"""Tests du contrat de modèle."""
from copy import deepcopy
from collections.abc import Iterator
from typing import Any, cast
from uuid import UUID

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, Table, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from api_core.main import get_app
from conf.database import get_session
from models.contracts.model import (
    ModelDocument,
    ModelStatus,
    StatusTransitionKind,
    validate_status_transition,
)
from models.database.model import Model, ModelVersion
from repositories import model as model_repository


@pytest.fixture(name="document")
def model_document_fixture() -> dict[str, Any]:
    """Construit un modèle minimal cohérent."""
    source = {"name": "Source", "description": "", "fields": [{"name": "amount", "type": "float"}]}
    return {
        "model": {
            "id": None,
            "name": "Exemple",
            "description": "",
            "version": "0.1.0",
            "status": "DRAFT",
            "archived": False,
            "metadata": {
                "manager": "",
                "author": "",
                "created_at": "",
                "updated_at": ""
            },
        },
        "sources": {"left": deepcopy(source), "right": deepcopy(source)},
        "transformations": [],
        "mapping": [{"id": "amount", "left": "amount", "right": "amount"}],
        "rules": [{"id": "equal", "mapping": "amount", "operation": "equal"}],
        "decision_policy": {"rules": [{"rule": "equal", "weight": 100}]},
        "test_report": [],
    }


def test_model_references_are_validated(document: dict[str, Any]) -> None:
    """Un modèle cohérent est accepté et une référence inconnue est rejetée."""
    ModelDocument.model_validate(document)
    document["rules"][0]["mapping"] = "absent"
    with pytest.raises(ValidationError, match="mapping inconnu"):
        ModelDocument.model_validate(document)


@pytest.mark.parametrize(
    ("section", "value"),
    [
        (
            "model", {
                "id": "",
                "name": "Exemple",
                "description": "",
                "version": "0.1.0",
                "status": "DRAFT",
                "archived": False,
                "metadata": {
                    "manager": "",
                    "author": "",
                    "created_at": "",
                    "updated_at": ""
                }
            }
        ),
        (
            "mapping", [{"id": "amount", "left": "absent", "right": "amount"}]
        ),
        (
            "mapping", [
                {"id": "amount", "left": "amount", "right": "amount"},
                {"id": "autre", "left": "amount", "right": "amount"}
            ]
        ),
        (
            "transformations", [
                {"source": "left", "input": "absent", "pipeline": [{"operation": "strip"}]}
            ]
        ),
        (
            "transformations", [{
                "source": "left",
                "input": "amount",
                "inputs": ["amount"],
                "pipeline": [{"operation": "strip"}]
            }]
        ),
        (
            "rules", [
                {"id": "equal", "mapping": "amount", "operation": "equal"},
                {"id": "equal", "mapping": "amount", "operation": "equal"},
            ]
        ),
        (
            "decision_policy", {"rules": [{"rule": "absent", "weight": 1}]}
        ),
        (
            "decision_policy", {"rules": [{"rule": "equal", "logic": "and", "weight": 1}]}
        ),
        (
            "decision_policy", {"thresholds": {"match": 20, "ambiguous": 30}}
        ),
    ],
)
def test_invalid_model_sections_are_rejected(
    document: dict[str, Any],
    section: str,
    value: object,
) -> None:
    """Rejette les incohérences structurelles et les références invalides."""
    document[section] = value
    with pytest.raises(ValidationError):
        ModelDocument.model_validate(document)


def test_transformed_fields_can_be_mapped(document: dict[str, Any]) -> None:
    """Accepte un champ créé par une transformation puis utilisé par un mapping."""
    document["transformations"] = [
        {
            "source": "left",
            "input": "amount",
            "output": "normalized",
            "pipeline": [{"operation": "abs"}]
        }
    ]
    document["mapping"][0]["left"] = "normalized"
    document["test_report"] = {"enabled": True, "metrics": []}
    ModelDocument.model_validate(document)


def test_validate_reports_independent_errors_together(
    document: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """La validation retourne les erreurs structurelles, références et opérations."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    document["model"]["status"] = "invalide"
    document["transformations"] = [{
        "source": "right",
        "input": "absent",
        "pipeline": [{
            "operation": "replace",
            "parameters": {"pattern": "[0-9]", "replacement": "x"},
        }],
    }]
    document["decision_policy"]["rules"] = [{"rule": "regle_A", "weight": 1}]
    document["rules"].append({
        "id": "missing_operation",
        "mapping": "amount",
        "operation": "inconnue",
    })
    with TestClient(get_app()) as client:
        response = client.post(
            "/model/validate",
            json=document,
            headers={"Authorization": "Bearer model-test-token"},
        )
    assert response.status_code == 422
    details = response.json()["detail"]
    messages = [item["msg"] for item in details]
    assert any("absent" in message and "right" in message for message in messages)
    assert any("regle_A" in message for message in messages)
    assert any("pattern" in message for message in messages)
    assert any("replacement" in message for message in messages)
    assert any("inconnue" in message for message in messages)
    assert any(item["loc"] == ["body", "model", "status"] for item in details)
    assert all("input" not in item and "ctx" not in item for item in details)


def test_validate_generated_model() -> None:
    """Le modèle d'exemple est cohérent pour les vérifications disponibles."""
    from pathlib import Path # pylint: disable=C0415
    import yaml # pylint: disable=C0415
    from functions.validate_model import ModelValidator # pylint: disable=C0415

    path = Path(__file__).resolve().parents[2] / "generated" / "model.yml"
    with path.open(encoding="utf-8") as file:
        document = yaml.safe_load(file)
    assert not ModelValidator().validate(document)


def test_validate_continues_after_malformed_transformation(
    document: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une transformation mal formée n'empêche pas de vérifier les suivantes."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    document["transformations"] = [
        {"source": "left", "input": "amount", "inputs": ["amount"], "pipeline": [
            {"operation": "strip"}
        ]},
        {"source": "right", "input": "inexistant", "pipeline": [{
            "operation": "cast",
            "parameters": {"target_type": "decimal", "precision": 2, "scale": 4},
        }]},
    ]
    with TestClient(get_app()) as client:
        response = client.post(
            "/model/validate", json=document,
            headers={"Authorization": "Bearer model-test-token"},
        )
    assert response.status_code == 422
    details = response.json()["detail"]
    assert any(item["loc"] == ["body", "transformations", 0] for item in details)
    assert any("inexistant" in item["msg"] for item in details)
    assert any("precision et scale" in item["msg"] for item in details)


def test_validate_detects_invalid_operation_values(
    document: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Les paramètres d'opérations invalides sont rapportés ensemble."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    document["transformations"] = [{
        "source": "left", "input": "amount", "pipeline": [{
            "operation": "regex_replace",
            "parameters": {"pattern": "[", "replacement": ""},
        }],
    }]
    document["rules"] = [{
        "id": "equal", "mapping": "amount", "operation": "string_similarity",
        "parameters": {"threshold": 2, "algorithm": "inconnu"},
    }]
    with TestClient(get_app()) as client:
        response = client.post(
            "/model/validate", json=document,
            headers={"Authorization": "Bearer model-test-token"},
        )
    assert response.status_code == 422
    locations = [item["loc"] for item in response.json()["detail"]]
    assert ["body", "transformations", 0, "pipeline", 0, "parameters", "pattern"] in locations
    assert ["body", "rules", 0, "parameters", "threshold"] in locations
    assert ["body", "rules", 0, "parameters", "algorithm"] in locations


@pytest.mark.parametrize("algorithm", ["jaro_winkler", "token_set_ratio"])
def test_validate_accepts_similarity_algorithm(
    document: dict[str, Any], monkeypatch: pytest.MonkeyPatch, algorithm: str
) -> None:
    """Les algorithmes de similarité sont acceptés par la validation du modèle."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    document["rules"][0]["operation"] = "string_similarity"
    document["rules"][0]["parameters"] = {"threshold": 0.8, "algorithm": algorithm}
    with TestClient(get_app()) as client:
        response = client.post(
            "/model/validate", json=document,
            headers={"Authorization": "Bearer model-test-token"},
        )
    assert response.status_code == 200, response.text


@pytest.fixture(name="model_session")
def model_session_fixture(sqlite_engine: Engine) -> Iterator[Session]:
    """Fournit une base isolée pour les modèles."""
    cast(Table, Model.__table__).create(sqlite_engine)
    cast(Table, ModelVersion.__table__).create(sqlite_engine)
    with sessionmaker(bind=sqlite_engine, expire_on_commit=False)() as session:
        yield session


def test_model_routes_create_validate_and_dry_run(
    document: dict[str, Any], model_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Contrôle l'authentification, les créations et l'absence de persistance en simulation."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    app = get_app()

    def override_session() -> Iterator[Session]:
        yield model_session

    app.dependency_overrides[get_session] = override_session
    headers = {"Authorization": "Bearer model-test-token"}
    with TestClient(app) as client:
        assert client.get("/model").status_code == 401
        assert client.post("/model/validate", json=document, headers=headers).status_code == 200
        simulated = client.post("/model?dry_run=true", json=document, headers=headers)
        assert simulated.status_code == 201
        UUID(simulated.json()["id"])
        assert len(list(model_session.scalars(select(Model)))) == 0
        assert len(list(model_session.scalars(select(ModelVersion)))) == 0
        document["model"]["id"] = "my-model"
        created = client.post("/model", json=document, headers=headers)
        assert created.status_code == 201
        assert created.json()["id"] == "my-model"
        document["model"]["version"] = "0.2.0"
        assert client.post("/model", json=document, headers=headers).status_code == 409
        assert client.post("/model?dry_run=true", json=document, headers=headers).status_code == 409
        assert client.get("/model", headers=headers).json() == [
            {
                "id": "my-model",
                "name": "Exemple",
                "version": "0.1.0",
                "status": "DRAFT",
                "archived": False,
            }
        ]
        document["rules"][0]["mapping"] = "absent"
        assert client.post("/model/validate", json=document, headers=headers).status_code == 422
        assert len(list(model_session.scalars(select(Model)))) == 1
        assert len(list(model_session.scalars(select(ModelVersion)))) == 1


@pytest.mark.parametrize(
    ("old_status", "new_status", "kind", "allowed"),
    [
        ("DRAFT", "TEST", "same", True),
        ("TEST", "DRAFT", "same", False),
        ("TEST", "SURVEY", "minor", True),
        ("SURVEY", "TEST", "minor", False),
        ("AUTONOMOUS", "TEST", "major", True),
        ("TEST", "SURVEY", "major", False),
        ("SURVEY", "TEST", "version", False),
        ("SURVEY", "DRAFT", "major", True),
    ],
)
def test_validation_centralisee_des_transitions(
    old_status: ModelStatus,
    new_status: ModelStatus,
    kind: StatusTransitionKind,
    allowed: bool,
) -> None:
    """La validation centrale couvre les transitions de statut indépendamment du dépôt."""
    if allowed:
        validate_status_transition(old_status, new_status, kind)
    else:
        with pytest.raises(ValueError):
            validate_status_transition(old_status, new_status, kind)


@pytest.mark.parametrize(
    ("old_status", "new_version", "new_status", "allowed"),
    [
        ("DRAFT", "1.0.0", "AUTONOMOUS", True),
        ("TEST", "1.0.0", "DRAFT", False),
        ("DRAFT", "1.0.1", "TEST", True),
        ("DRAFT", "1.0.1", "AUTONOMOUS", True),
        ("TEST", "1.0.1", "DRAFT", False),
        ("AUTONOMOUS", "1.1.0", "DRAFT", True),
        ("TEST", "1.1.0", "TEST", True),
        ("TEST", "1.1.0", "SURVEY", False),
        ("AUTONOMOUS", "2.0.0", "DRAFT", True),
        ("TEST", "2.0.0", "TEST", False),
        ("DRAFT", "1.0.2", "DRAFT", False),
        ("DRAFT", "1.2.0", "DRAFT", False),
        ("DRAFT", "0.9.9", "DRAFT", False),
    ],
)
def test_update_version_and_status_rules( # pylint: disable=R0913,R0917
    document: dict[str, Any],
    model_session: Session,
    old_status: str,
    new_version: str,
    new_status: str,
    allowed: bool,
) -> None:
    """Applique les transitions de version et de statut à la dernière version."""
    document["model"].update(id="model", version="1.0.0", status=old_status)
    repository = model_repository.ModelRepository(model_session)
    repository.create(ModelDocument.model_validate(document))
    document["model"].update(version=new_version, status=new_status, name="Modifié")
    updated = ModelDocument.model_validate(document)
    if not allowed:
        with pytest.raises(model_repository.ModelUpdateError):
            repository.update(updated)
        model = model_session.get(ModelVersion, ("model", "1.0.0"))
        assert model is not None
        assert model.archived is False
        assert len(list(model_session.scalars(select(ModelVersion)))) == 1
        return
    assert repository.update(updated) == "model"
    previous = model_session.get(ModelVersion, ("model", "1.0.0"))
    selected = model_session.get(ModelVersion, ("model", new_version))
    assert previous is not None
    assert selected is not None
    assert selected.to_document() == updated.model_dump(mode="json")
    assert previous.archived is (new_version != "1.0.0")


def test_update_archived_versions_and_simulation(
    document: dict[str, Any],
    model_session: Session,
) -> None:
    """Protège l'historique et annule l'archivage et la création en simulation."""
    document["model"].update(id="model", version="1.0.0", archived=True)
    repository = model_repository.ModelRepository(model_session)
    repository.create(ModelDocument.model_validate(document))
    with pytest.raises(model_repository.ModelUpdateError, match="archivée"):
        repository.update(ModelDocument.model_validate(document))
    document["model"].update(version="1.0.1", archived=True)
    with pytest.raises(model_repository.ModelUpdateError, match="archivée"):
        repository.update(ModelDocument.model_validate(document))
    document["model"]["archived"] = False
    repository.update(ModelDocument.model_validate(document), dry_run=True)
    assert model_session.get(ModelVersion, ("model", "1.0.1")) is None
    repository.update(ModelDocument.model_validate(document))
    document["model"].update(version="1.0.2", name="Suivant")
    repository.update(ModelDocument.model_validate(document), dry_run=True)
    model = model_session.get(ModelVersion, ("model", "1.0.1"))
    assert model is not None
    assert model.archived is False
    assert model_session.get(ModelVersion, ("model", "1.0.2")) is None
    document["model"].update(version="1.0.1", archived=True)
    repository.update(ModelDocument.model_validate(document), dry_run=True)
    assert model.archived is False
    repository.update(ModelDocument.model_validate(document))
    assert model.archived is True
    document["model"].update(version="1.0.0", archived=False)
    with pytest.raises(model_repository.ModelUpdateError):
        repository.update(ModelDocument.model_validate(document))


@pytest.mark.parametrize("change", ["name", "metadata", "rules", "archive_and_name", "json_type"])
def test_version_autonome_refuse_toute_modification(
    document: dict[str, Any], model_session: Session, change: str,
) -> None:
    """Une version autonome ne peut pas être modifiée, même lors de son archivage."""
    document["model"].update(id="autonome", status="AUTONOMOUS")
    if change == "json_type":
        document["test_report"] = {"enabled": 1}
    repository = model_repository.ModelRepository(model_session)
    repository.create(ModelDocument.model_validate(document))
    changed = deepcopy(document)
    if change in ("name", "archive_and_name"):
        changed["model"]["name"] = "Autre nom"
    if change == "archive_and_name":
        changed["model"]["archived"] = True
    elif change == "metadata":
        changed["model"]["metadata"]["manager"] = "Autre responsable"
    elif change == "rules":
        changed["rules"][0]["operation"] = "autre_operation"
    elif change == "json_type":
        changed["test_report"]["enabled"] = True

    with pytest.raises(model_repository.ModelUpdateError, match="AUTONOMOUS"):
        repository.update(ModelDocument.model_validate(changed))
    saved = model_session.get(ModelVersion, ("autonome", document["model"]["version"]))
    assert saved is not None
    assert saved.to_document() == ModelDocument.model_validate(document).model_dump(mode="json")


def test_version_autonome_accepte_identique_archivage_et_successeur(
    document: dict[str, Any], model_session: Session,
) -> None:
    """Une requête identique, l'archivage seul et une nouvelle version restent possibles."""
    document["model"].update(id="autonome", status="AUTONOMOUS")
    repository = model_repository.ModelRepository(model_session)
    original = ModelDocument.model_validate(document)
    repository.create(original)
    assert repository.update(original) == "autonome"
    document["model"]["archived"] = True
    archived = ModelDocument.model_validate(document)
    assert repository.update(archived) == "autonome"
    assert repository.update(archived) == "autonome"
    with pytest.raises(model_repository.ModelUpdateError, match="désarchivée"):
        repository.update(original)
    document["model"].update(version="0.2.0", status="DRAFT", archived=False, name="Successeur")
    assert repository.update(ModelDocument.model_validate(document)) == "autonome"
    previous = model_session.get(ModelVersion, ("autonome", "0.1.0"))
    assert previous is not None
    assert previous.archived


def test_promotion_autonome_autorise_changement_de_contenu(
    document: dict[str, Any], model_session: Session,
) -> None:
    """La dernière modification peut accompagner la promotion du modèle."""
    document["model"].update(id="promotion", status="SURVEY")
    repository = model_repository.ModelRepository(model_session)
    repository.create(ModelDocument.model_validate(document))
    document["model"].update(status="AUTONOMOUS", name="Nom définitif")
    assert repository.update(ModelDocument.model_validate(document)) == "promotion"
    saved = model_session.get(ModelVersion, ("promotion", "0.1.0"))
    assert saved is not None
    assert saved.name == "Nom définitif"


def test_update_rolls_back_archiving_on_storage_error(
    document: dict[str, Any], model_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une erreur de stockage ne laisse pas la version précédente archivée."""
    document["model"].update(id="model", version="1.0.0")
    repository = model_repository.ModelRepository(model_session)
    repository.create(ModelDocument.model_validate(document))
    document["model"]["version"] = "1.0.1"

    def fail_flush() -> None:
        raise SQLAlchemyError("Erreur de stockage")

    with monkeypatch.context() as patch:
        patch.setattr(model_session, "flush", fail_flush)
        with pytest.raises(SQLAlchemyError):
            repository.update(ModelDocument.model_validate(document))
    previous = model_session.get(ModelVersion, ("model", "1.0.0"))
    assert previous is not None
    assert previous.archived is False
    assert model_session.get(ModelVersion, ("model", "1.0.1")) is None


def test_update_route_errors_and_persistence(
    document: dict[str, Any], model_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie l'authentification, les erreurs API et la mise à jour complète."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    app = get_app()

    def override_session() -> Iterator[Session]:
        yield model_session

    app.dependency_overrides[get_session] = override_session
    headers = {"Authorization": "Bearer model-test-token"}
    with TestClient(app) as client:
        assert client.put("/model", json=document).status_code == 401
        assert client.put("/model", json=document, headers=headers).status_code == 422
        document["model"]["id"] = "model"
        assert client.put("/model", json=document, headers=headers).status_code == 404
        assert client.post("/model", json=document, headers=headers).status_code == 201
        document["model"].update(version="0.1.2", name="Invalide")
        assert client.put("/model", json=document, headers=headers).status_code == 409
        document["model"].update(version="0.1.1", status="TEST", name="Modifié")
        simulated = client.put("/model?dry_run=true", json=document, headers=headers)
        assert simulated.json() == {"id": "model", "dry_run": True}
        assert client.get("/model/model", headers=headers).json()["document"]["model"]["version"] \
            == "0.1.0"
        response = client.put("/model", json=document, headers=headers)
        assert response.status_code == 200
        assert response.json() == {"id": "model", "dry_run": False}
        assert client.get("/model/model", headers=headers).json()["document"] \
            == ModelDocument.model_validate(document).model_dump(mode="json")
        previous = client.get("/model/model?version=0.1.0", headers=headers).json()
        assert previous["document"]["model"]["archived"] is True


def test_creation_successeure_protegee_contre_une_version_obsolete(
    document: dict[str, Any], model_session: Session, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La création conditionnelle ne modifie jamais la version existante ou concurrente."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    app = get_app()

    def override_session() -> Iterator[Session]:
        yield model_session

    app.dependency_overrides[get_session] = override_session
    document["model"].update(id="model", status="TEST", archived=True)
    with TestClient(app, headers={"Authorization": "Bearer model-test-token"}) as client:
        assert client.post("/model", json=document).status_code == 201
        original = ModelDocument.model_validate(document).model_dump(mode="json")
        document["model"].update(name="Ne doit pas remplacer")
        same = client.put("/model?base_version=0.1.0", json=document)
        assert same.status_code == 409
        assert "nouvelle version" in same.json()["detail"]
        document["model"].update(version="0.1.1", archived=False, name="Successeur")
        simulated = client.put("/model?base_version=0.1.0&dry_run=true", json=document)
        assert simulated.status_code == 200
        assert client.get("/model/model").json()["document"] == original
        assert client.put("/model?base_version=0.1.0", json=document).status_code == 200
        document["model"]["name"] = "Modification concurrente interdite"
        stale = client.put("/model?base_version=0.1.0", json=document)
        assert stale.status_code == 409
        assert "plus la dernière" in stale.json()["detail"]
        assert client.get("/model/model").json()["document"]["model"]["name"] == "Successeur"
        assert client.get("/model/model?version=0.1.0").json()["document"] == original


def test_api_refuse_la_modification_d_une_version_autonome(
    document: dict[str, Any], model_session: Session, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """L'API retourne un conflit et conserve la version autonome enregistrée."""
    document["model"].update(id="autonome", status="AUTONOMOUS")
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    app = get_app()

    def override_session() -> Iterator[Session]:
        yield model_session

    app.dependency_overrides[get_session] = override_session
    headers = {"Authorization": "Bearer model-test-token"}
    with TestClient(app, headers=headers) as client:
        assert client.post("/model", json=document).status_code == 201
        modified = deepcopy(document)
        modified["model"]["name"] = "Modification interdite"
        response = client.put("/model", json=modified)
        assert response.status_code == 409
        assert "AUTONOMOUS" in response.json()["detail"]
        assert client.get("/model/autonome").json()["document"]["model"]["name"] == "Exemple"


def test_creation_persists_generated_uuid(document: dict[str, Any], model_session: Session) -> None:
    """Enregistre l'identité, les métadonnées et le contenu JSONB sans duplication."""
    model_id = (
        model_repository
            .ModelRepository(model_session)
            .create(ModelDocument.model_validate(document))
    )
    UUID(model_id)
    saved = model_session.get(Model, model_id)
    assert saved is not None
    version = model_session.get(ModelVersion, (model_id, "0.1.0"))
    assert version is not None
    document["model"]["id"] = model_id
    assert version.to_document() == ModelDocument.model_validate(document).model_dump(mode="json")
    assert "model" not in version.document
    assert model_session.execute(
        text("SELECT typeof(document) FROM model_versions")
    ).scalar_one() == "blob"


def test_get_model_versions_and_complete_document(
    document: dict[str, Any], model_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retourne la version sémantique demandée et signale les absences."""
    document["model"]["id"] = "my-model"
    model_repository.ModelRepository(model_session).create(ModelDocument.model_validate(document))
    original = model_session.get(ModelVersion, ("my-model", "0.1.0"))
    assert original is not None
    for version in ("0.9.0", "0.10.0"):
        model_session.add(ModelVersion(
            model_id="my-model", version=version, name=version,
            description=original.description, status=original.status, archived=original.archived,
            manager=original.manager, author=original.author, created_at=original.created_at,
            updated_at=original.updated_at, document=deepcopy(original.document),
        ))
    model_session.commit()
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "model-test-token")
    app = get_app()

    def override_session() -> Iterator[Session]:
        yield model_session

    app.dependency_overrides[get_session] = override_session
    headers = {"Authorization": "Bearer model-test-token"}
    with TestClient(app) as client:
        assert client.get("/model/my-model").status_code == 401
        response = client.get("/model/my-model", headers=headers)
        assert response.status_code == 200
        assert set(response.json()["versions"]) == {"0.1.0", "0.9.0", "0.10.0"}
        expected = deepcopy(document)
        expected["model"]["version"] = "0.10.0"
        expected["model"]["name"] = "0.10.0"
        assert response.json()["document"] == ModelDocument.model_validate(expected).model_dump(
            mode="json"
        )
        selected = client.get("/model/my-model?version=0.1.0", headers=headers)
        assert selected.json()["document"] == ModelDocument.model_validate(document).model_dump(
            mode="json"
        )
        assert client.get("/model/absent", headers=headers).status_code == 404
        assert client.get("/model/my-model?version=9.0.0", headers=headers).status_code == 404


def test_creation_rolls_back_identity_when_version_insert_fails(
    document: dict[str, Any], model_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une erreur de création de version ne laisse pas d'identité orpheline."""
    def fail_version(**_values: Any) -> None:
        del _values
        raise SQLAlchemyError("Erreur de stockage")

    monkeypatch.setattr(model_repository, "ModelVersion", fail_version)
    with pytest.raises(SQLAlchemyError):
        (
            model_repository
                .ModelRepository(model_session)
                .create(ModelDocument.model_validate(document))
        )
    assert not list(model_session.scalars(select(Model)))
    assert not list(model_session.scalars(select(ModelVersion)))


def test_model_version_requires_existing_model(model_session: Session) -> None:
    """La clé étrangère interdit une version sans modèle logique."""
    model_session.add(ModelVersion(
        model_id="absent",
        version="0.1.0",
        name="Exemple",
        description="",
        status="DRAFT",
        archived=False,
        manager="",
        author="",
        created_at="",
        updated_at="",
        document={},
    ))
    with pytest.raises(IntegrityError):
        model_session.flush()
    model_session.rollback()


def test_model_version_number_is_unique_per_model(
    document: dict[str, Any],
    model_session: Session,
) -> None:
    """Une même version ne peut être enregistrée deux fois pour un modèle."""
    model_id = (
        model_repository
            .ModelRepository(model_session)
            .create(ModelDocument.model_validate(document))
    )
    duplicate = ModelVersion(
        model_id=model_id,
        version="0.1.0",
        name="Exemple",
        description="",
        status="DRAFT",
        archived=False,
        manager="",
        author="",
        created_at="",
        updated_at="",
        document={},
    )
    model_session.add(duplicate)
    with pytest.raises(IntegrityError):
        model_session.flush()
    model_session.rollback()
