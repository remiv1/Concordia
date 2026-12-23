"""Tests des parcours IA avec un fournisseur simulé."""
from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
import json
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker

from api_ai.main import get_app
from api_ai.service import AIResult, AIWarning
from api_ai.workflows import Sample
from conf.database import get_session
from repositories.model import ModelRepository
from test_reconciliation import SCENARIOS
from test_run_execution import _ambiguous_run, _enqueue, _process, queue_api # type: ignore  # pylint: disable=W0611


@pytest.mark.parametrize(("total", "expected"), [(1, 1), (14, 14), (15, 15), (150, 15), (151, 16)])
def test_taille_echantillon(total: int, expected: int) -> None:
    """La taille de l'échantillon respecte les seuils métier."""
    assert len(Sample(total=total, rows=[{"valeur": "x"}] * expected).rows) == expected
    with pytest.raises(ValidationError):
        Sample(total=total, rows=[{"valeur": "x"}] * (expected + 1))


def _client(factory: sessionmaker[Session]) -> TestClient:
    app = get_app()

    def override_session() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    return TestClient(app, headers={"Authorization": "Bearer run-queue-token"})


def _response(document: dict[str, Any]) -> AIResult:
    return AIResult(text=json.dumps({"document": document, "explanation": "À vérifier."}))


def test_creation_assistee_valide_et_sans_persistance(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """La création renvoie un brouillon validé sans enregistrer le modèle."""
    factory = queue_api[1]
    doc = deepcopy(SCENARIOS["model"])
    doc["model"]["metadata"]["manager"] = "responsable-fictif"
    sample = {"total": 15, "rows": [{"valeur": "exemple"}] * 15}
    with _client(factory) as client, patch(
        "api_ai.workflows.generate",
        return_value=_response(doc),
    ) as generate:
        response = client.post("/ai/creation", json={
            "document": doc, "samples": {"left": sample, "right": sample},
        })
        prompt = generate.call_args.args[0]
        assert "responsable-fictif" not in prompt
        assert "cast vers date ou datetime" in prompt
        assert "format_" in prompt
        assert "ne choisis pas arbitrairement" in prompt
        assert generate.call_count == 1
    assert response.status_code == 200
    assert response.json()["warning"] is None
    assert response.json()["proposal"]["document"] == doc
    with factory() as session:
        assert len(ModelRepository(session).list_models()) == 1


def test_creation_signale_reponse_invalide_ou_service_absent(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Une réponse incorrecte ou indisponible ne produit aucun brouillon."""
    factory = queue_api[1]
    sample = {"total": 1, "rows": [{"valeur": "exemple"}]}
    payload = {"document": SCENARIOS["model"], "samples": {"left": sample, "right": sample}}
    with _client(factory) as client:
        with patch("api_ai.workflows.generate", return_value=AIResult(text="réponse invalide")):
            invalid = client.post("/ai/creation", json=payload).json()
        with patch("api_ai.workflows.generate", return_value=AIResult(
            warning=AIWarning("unavailable", "Service indisponible."),
        )):
            unavailable = client.post("/ai/creation", json=payload).json()
    assert invalid["proposal"] is None
    assert invalid["warning"]["code"] == "invalid_response"
    assert unavailable["proposal"] is None
    assert unavailable["warning"]["code"] == "unavailable"


def test_creation_signale_les_diagnostics_du_modele_invalide(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Les diagnostics métier sont retournés sans enregistrer la proposition."""
    factory = queue_api[1]
    proposed = deepcopy(SCENARIOS["model"])
    proposed["rules"][0]["mapping"] = "mapping-inconnu"
    sample = {"total": 1, "rows": [{"valeur": "exemple"}]}
    payload = {"document": SCENARIOS["model"], "samples": {"left": sample, "right": sample}}
    with _client(factory) as client, patch(
        "api_ai.workflows.generate", return_value=_response(proposed),
    ) as generate:
        result = client.post("/ai/creation", json=payload).json()
    assert generate.call_count == 2
    assert result["proposal"] is None
    assert result["warning"]["code"] == "invalid_response"
    assert any(
        issue["loc"] == ["body", "rules", 0, "mapping"]
        and "mapping-inconnu" in issue["msg"]
        for issue in result["warning"]["details"]
    )
    with factory() as session:
        assert len(ModelRepository(session).list_models()) == 1


def test_creation_corrige_une_proposition_invalide_une_seule_fois(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """La correction reçoit les diagnostics et reste soumise à la validation."""
    factory = queue_api[1]
    invalid = deepcopy(SCENARIOS["model"])
    invalid["transformations"] = [{
        "source": "left", "input": "reference",
        "pipeline": [{"operation": "cast", "parameters": {"target_type": "date"}}],
    }]
    corrected = deepcopy(invalid)
    corrected["transformations"][0]["pipeline"][0]["parameters"]["format_"] = "%Y-%m-%d"
    sample = {"total": 1, "rows": [{"valeur": "exemple"}]}
    payload = {"document": SCENARIOS["model"], "samples": {"left": sample, "right": sample}}
    with _client(factory) as client, patch(
        "api_ai.workflows.generate",
        side_effect=[_response(invalid), _response(corrected)],
    ) as generate:
        result = client.post("/ai/creation", json=payload).json()
    assert result["warning"] is None
    assert result["proposal"]["document"] == corrected
    assert generate.call_count == 2
    correction_prompt = generate.call_args_list[1].args[0]
    assert "proposition_precedente" in correction_prompt
    assert "diagnostics" in correction_prompt
    assert "format_ est requis pour une conversion de date" in correction_prompt
    assert generate.call_args_list[0].kwargs == generate.call_args_list[1].kwargs
    with factory() as session:
        assert len(ModelRepository(session).list_models()) == 1


def test_evolution_sans_reponse_n_enregistre_pas_de_proposition(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Un échec IA ne crée pas de proposition ni ne modifie les décisions."""
    core, factory, payload = queue_api
    location = _ambiguous_run(core, factory, payload)
    assert core.post(f"{location}/reviews", json={
        "candidate_index": 0, "action": "reject", "expected_revision": 0,
    }).status_code == 201
    initial = core.get(f"{location}/results").json()
    with _client(factory) as client, patch(
        "api_ai.workflows.generate",
        return_value=AIResult(warning=AIWarning("timeout", "Délai dépassé.")),
    ):
        response = client.post("/ai/proposals", params={"model_id": payload["model_id"]})
        assert response.json()["warning"]["code"] == "timeout"
        assert response.json()["proposal"] is None
        assert client.get("/ai/proposals", params={"model_id": payload["model_id"]}).json() == []
    assert core.get(f"{location}/results").json() == initial


def test_evolution_rassemble_decisions_courantes_et_attend_validation(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Les décisions corrigées alimentent une proposition persistée et révisable."""
    core, factory, payload = queue_api
    location = _ambiguous_run(core, factory, payload)
    rejected = core.post(f"{location}/reviews", json={
        "candidate_index": 0, "action": "reject", "reason": "premier avis",
        "expected_revision": 0,
    }).json()
    confirmed = core.post(f"{location}/reviews", json={
        "candidate_index": 0, "action": "confirm", "reason": "avis corrigé",
        "expected_revision": rejected["id"],
    }).json()
    initial_results = core.get(f"{location}/results").json()
    second_location = _enqueue(core, payload)
    _process(factory, second_location)
    model_id = payload["model_id"]
    with factory() as session:
        model = ModelRepository(session).get(model_id)
        assert model is not None
        document = model.to_document()
    with _client(factory) as client, patch(
        "api_ai.workflows.generate", return_value=_response(document),
    ) as generate:
        response = client.post("/ai/proposals", params={"model_id": model_id})
        assert response.status_code == 200
        proposal = response.json()["proposal"]
        prompt = generate.call_args.args[0]
        assert location.rsplit("/", 1)[-1] in prompt
        assert second_location.rsplit("/", 1)[-1] in prompt
        assert "avis corrigé" in prompt
        assert "premier avis" not in prompt
        assert proposal["evidence"][0]["review_ids"] == [confirmed["id"]]
        assert proposal["status"] == "pending"
        assert client.get(
            "/ai/proposals",
            params={"model_id": model_id}
        ).json()[0]["id"] == proposal["id"]
        assert client.get(f"/ai/proposals/{proposal['id']}").json()["base_current"]
        assert core.get(f"/model/{model_id}").json()["document"] == document
        version = proposal["document"]
        dry_run = core.put(
            "/model",
            params={
                "base_version": proposal["base_version"],
                "proposal_id": proposal["id"],
                "dry_run": True,
            },
            json=version,
        )
        assert dry_run.status_code == 200
        assert client.get(f"/ai/proposals/{proposal['id']}").json()["status"] == "pending"
        saved = core.put("/model", params={
            "base_version": proposal["base_version"], "proposal_id": proposal["id"],
        }, json=version)
        assert saved.status_code == 200
        assert client.get(f"/ai/proposals/{proposal['id']}").json()["status"] == "applied"
        assert core.get(f"{location}/results").json() == initial_results


def test_evolution_refuse_une_base_modifiee(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Une proposition périmée ne peut pas modifier le modèle."""
    core, factory, payload = queue_api
    location = _ambiguous_run(core, factory, payload)
    assert core.post(f"{location}/reviews", json={
        "candidate_index": 0, "action": "reject", "expected_revision": 0,
    }).status_code == 201
    model_id = payload["model_id"]
    with factory() as session:
        model = ModelRepository(session).get(model_id)
        assert model is not None
        document = model.to_document()
    with _client(factory) as client, patch(
        "api_ai.workflows.generate",
        return_value=_response(document)
    ):
        proposal = client.post("/ai/proposals", params={"model_id": model_id}).json()["proposal"]
        document["model"]["description"] = "Modification simultanée"
        assert core.put("/model", json=document).status_code == 200
        assert not client.get(f"/ai/proposals/{proposal['id']}").json()["base_current"]
        response = core.put("/model", params={
            "base_version": proposal["base_version"], "proposal_id": proposal["id"],
        }, json=proposal["document"])
        assert response.status_code == 409
        assert client.get(f"/ai/proposals/{proposal['id']}").json()["status"] == "pending"


def test_evolution_ignore_les_runs_des_anciennes_versions(
    queue_api: tuple[TestClient, sessionmaker[Session], dict[str, str]], # pylint: disable=W0621
) -> None:
    """Seuls les runs de la dernière version sont transmis à l'IA."""
    core, factory, payload = queue_api
    old_location = _ambiguous_run(core, factory, payload)
    old_run = core.get(old_location).json()
    model_id = payload["model_id"]
    document = core.get(f"/model/{model_id}").json()["document"]
    document["model"]["version"] = "1.0.1"
    assert core.put("/model", json=document).status_code == 200
    current_payload = {
        **payload, "model_version": "1.0.1",
        "left_bronze_id": old_run["left_bronze_id"],
        "right_bronze_id": old_run["right_bronze_id"],
    }
    new_location = _enqueue(core, current_payload)
    _process(factory, new_location)
    assert core.post(f"{new_location}/reviews", json={
        "candidate_index": 0, "action": "reject", "expected_revision": 0,
    }).status_code == 201
    document = core.get(f"/model/{model_id}").json()["document"]
    with _client(factory) as client, patch(
        "api_ai.workflows.generate", return_value=_response(document),
    ) as generate:
        response = client.post("/ai/proposals", params={"model_id": model_id})
        assert response.status_code == 200
        prompt = generate.call_args.args[0]
        assert new_location.rsplit("/", 1)[-1] in prompt
        assert old_location.rsplit("/", 1)[-1] not in prompt
        proposal = response.json()["proposal"]
        rejected = client.post(f"/ai/proposals/{proposal['id']}/reject")
        assert rejected.json()["status"] == "rejected"
        assert core.put("/model", params={
            "base_version": proposal["base_version"], "proposal_id": proposal["id"],
        }, json=proposal["document"]).status_code == 409
