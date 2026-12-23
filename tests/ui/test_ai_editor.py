"""Vérifie l'intégration des propositions IA dans l'atelier."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch
from uuid import uuid4

from functions.catalog import catalog
from test_editor import FormParser
from ui.api_ui import editor, http
from ui.api_ui.main import create_app


def test_delai_ia_tient_compte_de_la_correction() -> None:
    """Le délai IA configurable n'affecte pas les autres services."""
    app = create_app({
        "TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token",
        "AI_READ_TIMEOUT": 360.0,
    })
    with app.app_context(), patch(
        "ui.api_ui.http.requests.request", return_value=Mock(status_code=200),
    ) as request:
        http.api("POST", "/ai/creation", "ai")
        http.api("GET", "/model")
    assert request.call_args_list[0].kwargs["timeout"] == (5, 360.0)
    assert request.call_args_list[1].kwargs["timeout"] == (5, 120)


def test_creation_assistee_affiche_un_brouillon_sans_enregistrer() -> None:
    """L'éditeur transmet les échantillons et affiche la proposition sans la sauvegarder."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    requests: list[tuple[str, str]] = []
    sample = {"total": 1, "rows": [{"valeur": "exemple"}]}

    def api(method: str, endpoint: str, service: str = "core", **kwargs: Any) -> Any:
        requests.append((method, endpoint))
        if endpoint == "/model/operations":
            return catalog().model_dump()
        assert (method, endpoint, service) == ("POST", "/ai/creation", "ai")
        assert kwargs["json"]["samples"] == {"left": sample, "right": sample}
        document = deepcopy(kwargs["json"]["document"])
        document["model"]["name"] = "Proposition"
        return {"proposal": {"document": document, "explanation": "À vérifier."}, "warning": None}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        form = FormParser()
        form.feed(client.get("/models/edit").get_data(as_text=True))
        files = client.post("/models/edit", data={
            **form.form, "editor_action": "step:1", "/model/name": "Essai",
        })
        form = FormParser()
        form.feed(files.get_data(as_text=True))
        response = client.post("/models/edit", data={
            **form.form, "editor_action": "ai_create",
            "ai_samples": json.dumps({"left": sample, "right": sample}),
        })
    assert response.status_code == 200
    assert "Proposition" in response.get_data(as_text=True)
    assert "À vérifier." in response.get_data(as_text=True)
    assert ("POST", "/model") not in requests


def test_creation_assistee_affiche_les_diagnostics_sans_enregistrer() -> None:
    """L'éditeur affiche les diagnostics d'une proposition rejetée."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    requests: list[tuple[str, str]] = []
    sample = {"total": 1, "rows": [{"valeur": "exemple"}]}

    def api(method: str, endpoint: str, service: str = "core", **kwargs: Any) -> Any: # pylint: disable=W0613
        requests.append((method, endpoint))
        if endpoint == "/model/operations":
            return catalog().model_dump()
        assert (method, endpoint, service) == ("POST", "/ai/creation", "ai")
        return {
            "proposal": None,
            "warning": {
                "code": "invalid_response", "message": "Modèle invalide.",
                "details": [{"loc": ["body", "rules", 0, "mapping"], "msg": "Mapping inconnu."}],
            },
        }

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        form = FormParser()
        form.feed(client.get("/models/edit").get_data(as_text=True))
        response = client.post("/models/edit", data={
            **form.form, "editor_action": "ai_create",
            "ai_samples": json.dumps({"left": sample, "right": sample}),
        })
    assert response.status_code == 200
    assert "Modèle invalide." in response.get_data(as_text=True)
    assert "Mapping inconnu." in response.get_data(as_text=True)
    assert ("POST", "/model") not in requests


def test_evolution_affiche_les_diagnostics() -> None:
    """La page des évolutions affiche les diagnostics d'une proposition rejetée."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    document = editor.new_model()
    model_id = document["model"]["id"]

    def api(method: str, endpoint: str, service: str = "core", **kwargs: Any) -> Any: # pylint: disable=W0613
        if endpoint == f"/model/{model_id}":
            return {"document": document}
        if method == "GET" and endpoint == "/ai/proposals":
            return []
        assert (method, endpoint, service) == ("POST", "/ai/proposals", "ai")
        return {
            "proposal": None,
            "warning": {
                "code": "invalid_response", "message": "Modèle invalide.",
                "details": [{"loc": ["body", "rules", 0], "msg": "Règle inconnue."}],
            },
        }

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        form = FormParser()
        form.feed(client.get(f"/models/proposals?id={model_id}").get_data(as_text=True))
        response = client.post("/models/proposals", data=form.form)
    assert response.status_code == 200
    assert "Modèle invalide." in response.get_data(as_text=True)
    assert "Règle inconnue." in response.get_data(as_text=True)


def test_proposition_perimee_ne_s_ouvre_pas_dans_l_editeur() -> None:
    """Une proposition périmée ne donne pas accès à la création d'une version."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    with app.test_client() as client, patch(
        "ui.api_ui.http.api_json", return_value={"status": "pending", "base_current": False},
    ):
        response = client.get(f"/models/proposals/{uuid4()}/edit")
    assert response.status_code == 409


def test_editeur_conserve_la_proposition_jusqua_la_validation() -> None:
    """La vérification puis l'enregistrement transmettent la même proposition."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    proposal_id = str(uuid4())
    scenarios = json.loads(
        (Path(__file__).parents[1] / "fixtures/reconciliation/cases.json").read_text(
            encoding="utf-8",
        )
    )
    document = scenarios["model"]
    document["model"]["version"] = "1.0.1"
    updates: list[dict[str, Any]] = []

    def api(method: str, endpoint: str, service: str = "core", **kwargs: Any) -> Any: # pylint: disable=W0613
        if endpoint == f"/ai/proposals/{proposal_id}":
            return {
                "status": "pending", "base_current": True, "document": document,
                "base_version": "1.0.0", "explanation": "À vérifier.",
            }
        if endpoint == "/model/operations":
            return catalog().model_dump()
        if (method, endpoint) == ("POST", "/model/validate"):
            return {"valid": True}
        assert (method, endpoint) == ("PUT", "/model")
        updates.append(kwargs["params"])
        return {"id": document["model"]["id"]}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        response = client.get(f"/models/proposals/{proposal_id}/edit")
        assert response.status_code == 200
        form = FormParser()
        form.feed(response.get_data(as_text=True))
        response = client.post("/models/edit", data={**form.form, "editor_action": "step:4"})
        form = FormParser()
        form.feed(response.get_data(as_text=True))
        response = client.post("/models/edit", data={**form.form, "editor_action": "validate"})
        assert "Le modèle est valide." in response.get_data(as_text=True)
        form = FormParser()
        form.feed(response.get_data(as_text=True))
        response = client.post("/models/edit", data={**form.form, "editor_action": "save"})
        assert response.status_code == 303
    assert updates == [
        {"base_version": "1.0.0", "proposal_id": proposal_id, "dry_run": True},
        {"base_version": "1.0.0", "proposal_id": proposal_id},
    ]
