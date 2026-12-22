"""Vérifie le parcours asynchrone du run sur une base SQLite isolée."""
from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Barrier
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from api_core.main import get_app
from conf.database import Base, enable_foreign_keys, get_session, initialize_database
from models.contracts.model import ModelDocument
from models.database.bronze import Bronze
from models.database.run import Run
from models.database.silver import Silver
from repositories.model import ModelRepository
from repositories.run import RunRepository
from test_reconciliation import SCENARIOS
from ui.api_ui.main import create_app


@pytest.fixture
def queue_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, sessionmaker[Session], dict[str, str]]]:
    """Fournit une file persistée et des sessions distinctes pour l'API et le worker."""
    engine = create_engine(f"sqlite:///{tmp_path / 'runs.db'}")
    event.listen(engine, "connect", enable_foreign_keys)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.create_all(engine)

    raw = SCENARIOS["model"]
    case = SCENARIOS["cases"]["un_vers_plusieurs"]
    with factory() as session:
        model_id = ModelRepository(session).create(ModelDocument.model_validate(raw))
        left = Bronze(side="left", data=case["left"], source_sha256="1" * 64)
        right = Bronze(side="right", data=case["right"], source_sha256="2" * 64)
        session.add_all((left, right))
        session.commit()
        payload = {
            "model_id": model_id,
            "model_version": raw["model"]["version"],
            "left_bronze_id": str(left.id),
            "right_bronze_id": str(right.id),
        }

    def override_session() -> Iterator[Session]:
        with factory() as session:
            yield session

    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "run-queue-token")
    app = get_app()
    app.dependency_overrides[get_session] = override_session
    with TestClient(app, headers={"Authorization": "Bearer run-queue-token"}) as client:
        yield client, factory, payload
    engine.dispose()


def _enqueue(client: TestClient, payload: dict[str, str]) -> str:
    response = client.post("/run", json=payload)
    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    location = response.headers["Location"]
    assert location == f"/run/{response.json()['id']}"
    return location


def _process(factory: sessionmaker[Session], location: str) -> None:
    with factory() as session:
        repository = RunRepository(session)
        expected = UUID(location.rsplit("/", 1)[-1])
        assert repository.claim_next() == expected
        repository.execute(expected)


def test_run_publie_le_resultat_du_modele_fige(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Le worker utilise l'ancien score même si la même version a été mise à jour."""
    client, factory, payload = queue_api
    location = _enqueue(client, payload)
    assert client.get(f"{location}/results").status_code == 409
    assert client.delete(f"/run/bronze/{payload['left_bronze_id']}").status_code == 409

    with factory() as session:
        updated = deepcopy(SCENARIOS["model"])
        updated["grouping"]["decision_policy"]["thresholds"]["match"] = 90
        updated["transformations"] = [{
            "source": "left", "input": "unites", "output": "unites_preparees",
            "pipeline": [{"operation": "cast", "parameters": {"target_type": "string"}}],
        }]
        ModelRepository(session).update(ModelDocument.model_validate(updated))
    _process(factory, location)

    run = client.get(location).json()
    assert run["status"] == "completed"
    assert run["error"] is None
    assert run["left_silver_id"] != run["right_silver_id"]
    assert client.delete(f"/run/silver/{run['right_silver_id']}").status_code == 409
    results = client.get(f"{location}/results")
    assert results.status_code == 200
    data = results.json()
    assert (data["matches"], data["ambiguous"]) == (1, 0)
    assert data["unmatched_left"] == []
    assert data["unmatched_right"] == []
    audit = client.get(f"/run/bronze/{payload['left_bronze_id']}/audit")
    assert audit.status_code == 200
    replay = audit.json()["audits"][0]
    assert replay["matches_silver"] is True
    assert replay["rows"][0]["transformations"] == []
    decision = data["decisions"][0]
    assert (decision["left"], decision["right"], decision["score"], decision["status"]) == (
        [1], [1, 2], "85", "match"
    )
    assert decision["reason"] == "threshold_reached"
    assert decision["rule_results"] == {
        "quantites_egales": "passed", "controle_egal": "not_evaluable"
    }
    assert decision["missing_fields"] == {
        "controle_egal": ["left.articles_controles", "right.articles_verifies"]
    }
    assert decision["thresholds"] == {"match": 85, "ambiguous": 65}
    assert decision["left_operations"] == [{"line": 1, "data": {"unites": "0.30"}}]
    assert decision["right_operations"] == [
        {"line": 1, "data": {"quantite": "0.10"}},
        {"line": 2, "data": {"quantite": "0.20"}},
    ]
    assert decision["rule_details"]["quantites_egales"]["left_value"] == "0.30"
    assert decision["rule_details"]["quantites_egales"]["right_value"] == "0.30"
    assert decision["score_details"][0]["contribution"] == "85"


def test_resultat_ancien_reste_consultable(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Un résultat enregistré avant l'enrichissement reste accessible."""
    client, factory, payload = queue_api
    location = _enqueue(client, payload)
    _process(factory, location)
    legacy: dict[str, Any] = {
        "matches": 1,
        "ambiguous": 0,
        "decisions": [{
            "left": [1], "right": [1, 2], "score": "85", "status": "match",
            "reason": "threshold_reached", "rule_results": {}, "missing_fields": {},
        }],
    }
    with factory() as session:
        run = session.get(Run, UUID(location.rsplit("/", 1)[-1]))
        assert run is not None
        run.results = legacy
        session.commit()

    response = client.get(f"{location}/results")
    assert response.status_code == 200
    assert response.json()["unmatched_left"] is None
    assert response.json()["below_threshold"] is None
    assert response.json()["decisions"][0]["rule_details"] is None


def test_configuration_rapport_provient_du_modele_fige(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Le rapport conserve l'état et les indicateurs du modèle au lancement."""
    client, factory, payload = queue_api
    with factory() as session:
        original = deepcopy(SCENARIOS["model"])
        original["model"]["status"] = "SURVEY"
        original["test_report"] = {"enabled": True, "metrics": ["rule_usage"]}
        ModelRepository(session).update(ModelDocument.model_validate(original))
    location = _enqueue(client, payload)
    with factory() as session:
        updated = deepcopy(original)
        updated["model"]["status"] = "AUTONOMOUS"
        updated["test_report"] = {"enabled": False, "metrics": []}
        ModelRepository(session).update(ModelDocument.model_validate(updated))
    response = client.get(f"{location}/report-settings")
    assert response.status_code == 200
    assert response.json() == {
        "model_status": "SURVEY",
        "test_report": {"enabled": True, "metrics": ["rule_usage"]},
        "rule_ids": [rule["id"] for rule in original["rules"]],
    }
    assert client.get(f"/run/{uuid4()}/report-settings").status_code == 404


def test_rapport_ui_avec_resultats_core(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """L'atelier produit les deux formats à partir d'une exécution Core réelle."""
    client, factory, payload = queue_api
    with factory() as session:
        document = deepcopy(SCENARIOS["model"])
        document["test_report"] = {"enabled": True, "metrics": [
            "decision_distribution", "deterministic_coverage", "rule_usage", "score_distribution",
        ]}
        ModelRepository(session).update(ModelDocument.model_validate(document))
    location = _enqueue(client, payload)
    _process(factory, location)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})

    def api(method: str, endpoint: str) -> Any:
        response = client.request(method, endpoint)
        assert response.status_code == 200, response.text
        return response.json()

    run_id = location.rsplit("/", 1)[-1]
    with app.test_client() as ui, patch("ui.api_ui.http.api_json", side_effect=api):
        page = ui.get(f"/runs/{run_id}")
        assert page.status_code == 200
        assert "Rapport de test" in page.get_data(as_text=True)
        markdown = ui.get(f"/runs/{run_id}/report").get_data(as_text=True)
        assert "| Concordance | 1 |" in markdown
        assert "| quantites_egales | 3 |" in markdown
        assert ui.get(f"/runs/{run_id}/report?format=pdf").data.startswith(b"%PDF-")


def test_resultat_expose_les_operations_non_rapprochees(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Les données source non confirmées restent visibles des deux côtés."""
    client, factory, payload = queue_api
    with factory() as session:
        left = Bronze(
            side="left", data=[{"unites": "0.30"}, {"unites": "99"}],
            source_sha256="6" * 64,
        )
        right = Bronze(
            side="right",
            data=[{"quantite": "0.10"}, {"quantite": "0.20"}, {"quantite": "123"}],
            source_sha256="7" * 64,
        )
        session.add_all((left, right))
        session.commit()
        payload = {
            **payload, "left_bronze_id": str(left.id), "right_bronze_id": str(right.id)
        }
    location = _enqueue(client, payload)
    _process(factory, location)

    data = client.get(f"{location}/results").json()
    assert data["unmatched_left"] == [{"line": 2, "data": {"unites": "99"}}]
    assert data["unmatched_right"] == [{"line": 3, "data": {"quantite": "123"}}]
    diagnostic = next(item for item in data["below_threshold"] if item["left"] == [2])
    assert diagnostic["status"] == "below_threshold"
    assert diagnostic["left_operations"] == [{"line": 2, "data": {"unites": "99"}}]
    assert diagnostic["rule_details"]["quantites_egales"]["result"] == "failed"


def test_run_choisit_la_derniere_version_non_archivee(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """La sélection automatique ignore les versions archivées, y compris si elles sont demandées."""
    client, factory, payload = queue_api
    with factory() as session:
        updated = deepcopy(SCENARIOS["model"])
        updated["model"]["version"] = "1.0.1"
        ModelRepository(session).update(ModelDocument.model_validate(updated))

    automatic = dict(payload)
    del automatic["model_version"]
    location = _enqueue(client, automatic)
    assert client.get(location).json()["model_version"] == "1.0.1"
    explicit = client.post("/run", json=payload)
    assert explicit.status_code == 404
    assert "archivée" in explicit.json()["detail"]


def test_archivage_interdit_les_nouveaux_runs_et_relances_mais_preserve_la_file(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Les runs déjà acceptés utilisent leur capture, mais aucun lancement ultérieur n'est admis."""
    client, factory, payload = queue_api
    pending = _enqueue(client, payload)
    failed = _enqueue(client, payload)
    assert client.post(f"{failed}/cancel").status_code == 200
    with factory() as session:
        document = deepcopy(SCENARIOS["model"])
        document["model"]["archived"] = True
        ModelRepository(session).update(ModelDocument.model_validate(document))

    explicit = client.post("/run", json=payload)
    assert explicit.status_code == 404
    assert "archivée" in explicit.json()["detail"]
    automatic = client.post("/run", json={
        key: value for key, value in payload.items() if key != "model_version"
    })
    assert automatic.status_code == 404
    retried = client.post(f"{failed}/retry")
    assert retried.status_code == 404
    assert "archivée" in retried.json()["detail"]
    assert client.get(failed).json()["status"] == "failed"
    _process(factory, pending)
    assert client.get(pending).json()["status"] == "completed"


def test_run_rejette_une_reference_inconnue(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Une référence inexistante ne crée aucun run en attente."""
    client, factory, payload = queue_api
    unknown = {**payload, "right_bronze_id": str(uuid4())}
    assert client.post("/run", json=unknown).status_code == 404
    with factory() as session:
        assert RunRepository(session).claim_next() is None


def test_liste_annule_et_relance_les_runs_selon_leur_etat(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Liste les runs paginés, annule l'attente et relance uniquement les échecs."""
    client, factory, payload = queue_api
    pending = _enqueue(client, payload)
    failed = _enqueue(client, payload)
    failed_id = UUID(failed.rsplit("/", 1)[-1])
    with factory() as session:
        run = session.get(Run, failed_id)
        assert run is not None
        run.fail("test_failure", "Échec simulé.")
        session.commit()

    page = client.get("/run?limit=1&offset=0&status=pending")
    assert page.status_code == 200
    assert page.json()["total"] == 1
    assert len(page.json()["items"]) == 1

    cancelled = client.post(f"{pending}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "failed"
    assert cancelled.json()["error"]["code"] == "cancelled"
    assert client.post(f"{pending}/cancel").status_code == 409

    retried = client.post(f"{failed}/retry")
    assert retried.status_code == 200
    assert retried.json()["status"] == "pending"
    assert retried.json()["error"] is None
    assert client.post(f"/run/{retried.json()['id']}/retry").status_code == 409


@pytest.mark.parametrize("query", ["limit=0", "limit=501", "offset=-1", "status=unknown"])
def test_pagination_refuse_les_filtres_invalides(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
    query: str,
) -> None:
    """Un filtre invalide n'est pas interprété comme une liste vide."""
    client, _, _ = queue_api
    assert client.get(f"/run?{query}").status_code == 422


def test_annulation_et_worker_ne_peuvent_pas_prendre_le_meme_run(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Le worker et l'annulation ne réussissent jamais tous les deux."""
    client, factory, payload = queue_api
    location = _enqueue(client, payload)
    barrier = Barrier(2, timeout=5)

    def claim() -> UUID | None:
        with factory() as session:
            barrier.wait()
            return RunRepository(session).claim_next()

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(claim)
        barrier.wait()
        cancelled = client.post(f"{location}/cancel")
        claimed = future.result(timeout=5)

    if claimed is None:
        assert cancelled.status_code == 200
        assert client.get(location).json()["error"]["code"] == "cancelled"
    else:
        assert cancelled.status_code == 409
        assert client.get(location).json()["status"] == "running"
        assert client.post(f"{location}/retry").status_code == 409


def test_une_seule_relance_concurrente_reussit(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Deux demandes concurrentes de reprise ne réinscrivent pas deux fois le run."""
    client, _, payload = queue_api
    location = _enqueue(client, payload)
    assert client.post(f"{location}/cancel").status_code == 200
    barrier = Barrier(2, timeout=5)

    def retry() -> int:
        barrier.wait()
        return client.post(f"{location}/retry").status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(retry), pool.submit(retry)
        assert sorted((first.result(timeout=5), second.result(timeout=5))) == [200, 409]
    assert client.get(location).json()["status"] == "pending"


def test_run_en_echec_ne_publie_ni_silver_ni_resultat(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Une donnée invalide entraîne un échec métier consultable."""
    client, factory, payload = queue_api
    malformed: list[dict[str, Any]] = [{"unites": "invalide"}]
    with factory() as session:
        bronze = Bronze(side="left", data=malformed, source_sha256="3" * 64)
        session.add(bronze)
        session.commit()
        payload = {**payload, "left_bronze_id": str(bronze.id)}

    location = _enqueue(client, payload)
    _process(factory, location)
    run = client.get(location).json()
    assert run["status"] == "failed"
    assert run["error"]["code"] == "reconciliation_failed"
    assert run["left_silver_id"] is None
    assert client.get(f"{location}/results").status_code == 409
    with factory() as session:
        assert session.scalars(select(Silver)).all() == []


def test_redemarrage_preserve_la_file_et_signale_le_run_interrompu(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Seul le run réclamé avant l'arrêt est marqué comme interrompu."""
    client, factory, payload = queue_api
    interrupted = _enqueue(client, payload)
    with factory() as session:
        claimed = RunRepository(session).claim_next()
        assert claimed is not None
        assert interrupted == f"/run/{claimed}"
    assert client.get(interrupted).json()["status"] == "running"
    pending = _enqueue(client, payload)

    with factory() as session:
        RunRepository(session).fail_interrupted()
    run = client.get(interrupted).json()
    assert run["status"] == "failed"
    assert run["error"]["code"] == "interrupted"
    assert client.get(pending).json()["status"] == "pending"
    _process(factory, pending)
    assert client.get(pending).json()["status"] == "completed"


def test_run_refuse_un_modele_draft(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Une version DRAFT ne peut être sélectionnée ni utilisée implicitement."""
    client, factory, payload = queue_api
    with factory() as session:
        draft = deepcopy(SCENARIOS["model"])
        draft["model"]["id"] = "draft-model"
        draft["model"]["status"] = "DRAFT"
        draft_id = ModelRepository(session).create(ModelDocument.model_validate(draft))
        draft_payload = {
            **payload,
            "model_id": draft_id,
            "model_version": draft["model"]["version"],
        }

    response = client.post("/run", json=draft_payload)
    assert response.status_code == 404
    assert "DRAFT" in response.json()["detail"]

    implicit = client.post("/run", json={
        key: value for key, value in draft_payload.items()
        if key != "model_version"
    })
    assert implicit.status_code == 404
    assert "aucune version" in implicit.json()["detail"].lower()


def test_force_desactive_la_limite_pour_le_run_uniquement(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Un run forcé franchit la limite, contrairement à un run ordinaire."""
    client, factory, payload = queue_api
    with factory() as session:
        updated = deepcopy(SCENARIOS["model"])
        del updated["grouping"]
        ModelRepository(session).update(ModelDocument.model_validate(updated))
        left = Bronze(
            side="left", data=[{"unites": i} for i in range(101)], source_sha256="4" * 64
        )
        right = Bronze(
            side="right", data=[{"quantite": i} for i in range(100)], source_sha256="5" * 64
        )
        session.add_all((left, right))
        session.commit()
        payload = {
            **payload, "left_bronze_id": str(left.id), "right_bronze_id": str(right.id)
        }

    normal = _enqueue(client, payload)
    forced_response = client.post("/run", json={**payload, "force": True})
    assert forced_response.status_code == 202
    forced = forced_response.headers["Location"]
    _process(factory, normal)
    assert client.get(normal).json()["error"]["code"] == "candidate_limit_exceeded"
    _process(factory, forced)
    assert client.get(forced).json()["status"] == "completed"
    assert client.get(f"{forced}/results").json()["matches"] == 100


def test_run_rejette_une_option_force_non_booleenne(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Une valeur ambiguë ne doit pas désactiver la limite."""
    client, _, payload = queue_api
    assert client.post("/run", json={**payload, "force": "true"}).status_code == 422


def test_migration_conserve_les_runs_existants(tmp_path: Path) -> None:
    """La migration conserve les runs existants et ne les force pas."""
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE runs (id TEXT PRIMARY KEY, status TEXT NOT NULL)"))
        connection.execute(text("INSERT INTO runs (id, status) VALUES ('ancien', 'pending')"))

    initialize_database(engine)
    initialize_database(engine)

    assert "force" in {column["name"] for column in inspect(engine).get_columns("runs")}
    with engine.connect() as connection:
        row = connection.execute(text("SELECT id, status, force FROM runs")).one()
    assert tuple(row) == ("ancien", "pending", 0)
    engine.dispose()
