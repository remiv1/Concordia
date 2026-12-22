"""Tests de préparation des jeux Bronze et Silver."""
from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, event, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Mapper, Session, sessionmaker

from api_core.main import get_app
from conf.database import Base, get_session
from functions.normalize import Dataset
from functions.transformation.dataset import DatasetTransformer, TransformationError
from models.contracts.model import ModelDocument
from models.database.bronze import Bronze
from models.database.model import ModelVersion
from models.database.silver import Silver
from repositories.model import ModelRepository


@pytest.fixture(name="document")
def document_fixture() -> ModelDocument:
    """Construit un modèle avec des transformations unaires et n-aires."""
    return ModelDocument.model_validate({
        "model": {
            "id": "test-run",
            "name": "Rapprochement",
            "description": "",
            "version": "1.0.0",
            "status": "TEST",
            "archived": False,
            "metadata": {"manager": "", "author": "", "created_at": "", "updated_at": ""},
        },
        "sources": {
            "left": {
                "name": "Gauche",
                "description": "",
                "fields": [{"name": "nom", "type": "string"}],
            },
            "right": {
                "name": "Droite",
                "description": "",
                "fields": [
                    {"name": "credit", "type": "float"},
                    {"name": "debit", "type": "float"},
                ],
            },
        },
        "transformations": [
            {
                "source": "left",
                "input": "nom",
                "output": "normalise",
                "pipeline": [{"operation": "strip"}, {"operation": "lower"}],
            },
            {
                "source": "left",
                "input": "normalise",
                "pipeline": [{"operation": "remove_accents"}],
            },
            {
                "source": "right",
                "inputs": ["credit", "debit"],
                "output": "montant",
                "pipeline": [
                    {
                        "operation": "cast",
                        "parameters": {
                            "values": ["credit", "debit"],
                            "target_type": "decimal",
                            "precision": 7,
                            "scale": 2,
                        },
                    },
                    {
                        "operation": "subtract",
                        "parameters": {"value": "credit", "decrement": "debit"},
                    },
                ],
            },
        ],
        "mapping": [],
        "rules": [],
        "decision_policy": {},
        "test_report": [],
    })


@pytest.fixture(name="run_client")
def run_client_fixture(
    document: ModelDocument, #pylint: disable=W0621
    monkeypatch: pytest.MonkeyPatch,
    sqlite_engine: Engine,
) -> Iterator[tuple[TestClient, Session]]:
    """Fournit une API et une base SQLite isolées avec clés étrangères actives."""
    Base.metadata.create_all(sqlite_engine)
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "run-test-token")
    with sessionmaker(bind=sqlite_engine, expire_on_commit=False)() as session:
        ModelRepository(session).create(document)
        app = get_app()

        def override_session() -> Iterator[Session]:
            yield session

        app.dependency_overrides[get_session] = override_session
        with TestClient(app, headers={"Authorization": "Bearer run-test-token"}) as client:
            yield client, session
        app.dependency_overrides.clear()


@pytest.fixture(name="request_data")
def request_data_fixture() -> dict[str, Any]:
    """Prépare deux jeux transmis directement en JSON."""
    return {
        "model_id": "test-run",
        "model_version": "1.0.0",
        "left": {"data": [{"nom": "  ÉLODIE  "}]},
        "right": {"data": [{"credit": "10.25", "debit": "2.10"}]},
    }


def test_transformations_respectent_ordre_cote_et_donnees_initiales(
    document: ModelDocument,
    request_data: dict[str, Any],
) -> None:
    """Les champs créés sont réutilisables et les calculs préservent les sources."""
    left = request_data["left"]["data"]
    right = request_data["right"]["data"]
    original = deepcopy(request_data)

    left_result = DatasetTransformer(left, document, "left").transform()
    right_result = DatasetTransformer(right, document, "right").transform()

    assert left_result == [{"nom": "  ÉLODIE  ", "normalise": "elodie"}]
    assert right_result == [{"credit": "10.25", "debit": "2.10", "montant": "8.15"}]
    assert request_data == original


def test_audit_trace_ligne_par_ligne(
    document: ModelDocument,
    request_data: dict[str, Any],
) -> None:
    """Expose les valeurs avant/après pour les opérations appliquées."""
    audit = DatasetTransformer(
        request_data["left"]["data"], document, "left"
    ).audit()

    assert audit["side"] == "left"
    assert audit["rows"][0]["line"] == 1
    assert audit["rows"][0]["input"] == {"nom": "  ÉLODIE  "}
    assert audit["rows"][0]["output"] == {
        "nom": "  ÉLODIE  ",
        "normalise": "elodie",
    }
    assert audit["rows"][0]["transformations"][0]["operations"][-1]["operation"] == "lower"


def test_audit_bronze_compare_avec_silver_et_rejette_un_bronze_absent(
    run_client: tuple[TestClient, Session],
) -> None:
    """Vérifie la cohérence Silver et signale une référence Bronze inconnue."""
    client, session = run_client
    bronze = Bronze(
        side="left",
        data=[{"nom": "  ÉLODIE  "}],
        source_sha256="a" * 64,
    )
    session.add(bronze)
    session.flush()
    silver = Silver(
        bronze_id=bronze.id,
        model_id="test-run",
        model_version="1.0.0",
        side="left",
        data=[{"nom": "  ÉLODIE  ", "normalise": "elodie"}],
    )
    session.add(silver)
    session.commit()

    response = client.get(f"/run/bronze/{bronze.id}/audit")

    assert response.status_code == 200
    audit = response.json()
    assert audit["bronze_id"] == str(bronze.id)
    assert audit["audits"][0]["matches_silver"] is True
    assert audit["audits"][0]["rows"][0]["output"]["normalise"] == "elodie"
    assert client.get(f"/run/bronze/{uuid4()}/audit").status_code == 404


def test_archivage_refuse_la_preparation_mais_preserve_l_audit_historique(
    run_client: tuple[TestClient, Session],
    request_data: dict[str, Any],
) -> None:
    """Un audit Silver sans capture reste lisible après l'archivage du modèle."""
    client, session = run_client
    prepared = client.post("/run/transform", json=request_data)
    assert prepared.status_code == 201
    bronze_id = prepared.json()["left"]["bronze_id"]
    model = session.get(ModelVersion, ("test-run", "1.0.0"))
    assert model is not None
    model.archived = True
    session.commit()

    response = client.post("/run/transform", json={
        **request_data, "left": {"data": [{"nom": "Nouvelle donnée"}]},
    })
    assert response.status_code == 404
    assert "archivée" in response.json()["detail"]
    assert len(list(session.scalars(select(Bronze)))) == 2
    audit = client.get(f"/run/bronze/{bronze_id}/audit")
    assert audit.status_code == 200
    assert audit.json()["audits"][0]["matches_silver"] is True


def test_audit_n_aire_serialise_les_decimaux_et_verifie_le_silver(
    run_client: tuple[TestClient, Session],
    request_data: dict[str, Any],
) -> None:
    """Le contrat OpenAPI couvre aussi les traces n-aires et les valeurs décimales."""
    client, _ = run_client
    prepared = client.post("/run/transform", json=request_data)
    assert prepared.status_code == 201
    right = prepared.json()["right"]
    response = client.get(f"/run/bronze/{right['bronze_id']}/audit")
    assert response.status_code == 200
    trace = response.json()["audits"][0]
    assert trace["matches_silver"] is True
    assert [row["output"] for row in trace["rows"]] == right["data"]
    assert trace["rows"][0]["transformations"][0]["operations"][1]["after"]["montant"] == "8.15"

    schema = client.get("/openapi.json").json()["paths"]["/run/bronze/{bronze_id}/audit"]
    assert schema["get"]["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/BronzeAudit"
    }


def test_audit_signale_une_transformation_impossible(
    run_client: tuple[TestClient, Session],
    request_data: dict[str, Any],
) -> None:
    """Un Bronze devenu incompatible renvoie un diagnostic, pas une trace vide."""
    client, session = run_client
    prepared = client.post("/run/transform", json=request_data)
    assert prepared.status_code == 201
    bronze_id = UUID(prepared.json()["right"]["bronze_id"])
    bronze = session.get(Bronze, bronze_id)
    assert bronze is not None
    bronze.data = [{"credit": "invalide", "debit": "2.10"}]
    session.commit()

    response = client.get(f"/run/bronze/{bronze_id}/audit")
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "transformation_failed"
    assert "ligne 1" in detail["message"]


@pytest.mark.parametrize(
    ("data", "side", "message"),
    [
        (
            [dict[str, str]()],
            "left",
            "Transformation left, ligne 1",
        ),
        (
            [{"credit": "invalide", "debit": "2.10"}],
            "right",
            "Transformation right, ligne 1",
        ),
    ],
)
def test_transformation_rejette_donnees_invalides(
    document: ModelDocument,
    data: Dataset,
    side: str,
    message: str,
) -> None:
    """Un champ absent ou une valeur invalide arrête le traitement avec son contexte."""
    with pytest.raises(TransformationError, match=message):
        DatasetTransformer(data, document, side).transform()


def test_operation_inconnue_rejetee_meme_si_jeu_vide(document: ModelDocument) -> None:
    """Un pipeline inconnu ne produit pas de succès pour un jeu vide."""
    raw = document.model_dump(mode="json")
    raw["transformations"][0]["pipeline"] = [{"operation": "inconnue"}]
    invalid = ModelDocument.model_validate(raw)
    with pytest.raises(TransformationError, match="Opération inconnue"):
        DatasetTransformer([], invalid, "left").transform()


def test_run_persiste_et_reutilise_bronze_avec_provenance_silver(
    run_client: tuple[TestClient, Session],
    request_data: dict[str, Any],
) -> None:
    """Les résultats Silver référencent les Bronze et la version du modèle."""
    client, session = run_client
    response = client.post("/run/transform", json=request_data)
    assert response.status_code == 201
    result = response.json()

    for side in ("left", "right"):
        bronze = session.get(Bronze, UUID(result[side]["bronze_id"]))
        silver = session.get(Silver, UUID(result[side]["silver_id"]))
        assert bronze is not None
        assert silver is not None
        assert bronze.data == request_data[side]["data"]
        assert silver.data == result[side]["data"]
        assert silver.bronze_id == bronze.id
        assert (silver.model_id, silver.model_version, silver.side) == ("test-run", "1.0.0", side)

    assert result["left"]["data"][0]["normalise"] == "elodie"
    assert result["right"]["data"][0]["montant"] == "8.15"

    request_data["left"] = {"bronze_id": result["left"]["bronze_id"]}
    repeated = client.post("/run/transform", json=request_data)
    assert repeated.status_code == 201
    assert repeated.json()["left"]["bronze_id"] == result["left"]["bronze_id"]
    assert repeated.json()["right"]["bronze_id"] == result["right"]["bronze_id"]
    assert repeated.json()["left"]["silver_id"] != result["left"]["silver_id"]
    assert len(list(session.scalars(select(Bronze)))) == 2


def test_echec_transformation_conserve_bronze_sans_creer_silver(
    run_client: tuple[TestClient, Session],
    request_data: dict[str, Any],
) -> None:
    """Une erreur de transformation retourne les deux UUID et ne crée aucun Silver."""
    client, session = run_client
    request_data["right"]["data"][0]["credit"] = "invalide"
    response = client.post("/run/transform", json=request_data)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "transformation_failed"
    assert "Transformation right, ligne 1" in detail["message"]
    for side in ("left", "right"):
        bronze = session.get(Bronze, UUID(detail[f"{side}_bronze_id"]))
        assert bronze is not None
        assert bronze.data == request_data[side]["data"]
    assert not list(session.scalars(select(Silver)))


def test_reference_bronze_absente_annule_la_creation_de_l_autre_cote(
    run_client: tuple[TestClient, Session],
    request_data: dict[str, Any],
) -> None:
    """Un échec avant persistance des deux côtés ne laisse aucun Bronze créé."""
    client, session = run_client
    request_data["right"] = {"bronze_id": str(uuid4())}
    response = client.post("/run/transform", json=request_data)

    assert response.status_code == 404
    assert not list(session.scalars(select(Bronze)))
    assert not list(session.scalars(select(Silver)))


def test_echec_persistance_silver_conserve_bronze(
    run_client: tuple[TestClient, Session],
    request_data: dict[str, Any],
) -> None:
    """Un échec d'écriture Silver retourne les UUID Bronze et annule les deux Silver."""
    client, session = run_client

    inserted_before_error = False

    def fail_silver(_mapper: Mapper[Silver], connection: Connection, silver: Silver) -> None:
        nonlocal inserted_before_error
        if silver.side == "left":
            inserted_before_error = connection.execute(select(Silver.id)).first() is not None
            raise SQLAlchemyError("Échec simulé")

    event.listen(Silver, "after_insert", fail_silver)
    try:
        response = client.post("/run/transform", json=request_data)
    finally:
        event.remove(Silver, "after_insert", fail_silver)

    assert inserted_before_error
    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail["code"] == "silver_persistence_failed"
    for side in ("left", "right"):
        assert session.get(Bronze, UUID(detail[f"{side}_bronze_id"])) is not None
    assert not list(session.scalars(select(Silver)))


def test_suppression_bronze_preserve_silver_et_version_du_modele(
    run_client: tuple[TestClient, Session],
    request_data: dict[str, Any],
) -> None:
    """Bronze disparaît sans effacer Silver, qui protège la version du modèle."""
    client, session = run_client
    response = client.post("/run/transform", json=request_data)
    assert response.status_code == 201
    result = response.json()
    bronze_id = UUID(result["left"]["bronze_id"])
    silver_id = UUID(result["left"]["silver_id"])

    assert client.delete(f"/run/bronze/{bronze_id}").status_code == 204
    session.expire_all()
    silver = session.get(Silver, silver_id)
    assert session.get(Bronze, bronze_id) is None
    assert silver is not None
    assert silver.bronze_id is None
    assert silver.data == result["left"]["data"]

    version = session.get(ModelVersion, ("test-run", "1.0.0"))
    assert version is not None
    session.delete(version)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    assert client.delete(f"/run/silver/{silver_id}").status_code == 204
    assert session.get(Silver, silver_id) is None
    assert session.get(Silver, UUID(result["right"]["silver_id"])) is not None
