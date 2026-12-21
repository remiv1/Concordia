"""Vérifie le parcours de création visuelle et le catalogue des opérations."""
from __future__ import annotations

from html.parser import HTMLParser
from io import BytesIO
from sys import modules
from types import ModuleType
from typing import Any, Literal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from api_core.main import get_app
from functions.catalog import catalog
from functions.transformation.dataset import DatasetTransformer
from functions.reconciliation import Reconciler
from models.contracts.model import ModelDocument
from personalized.registry import functions, invoke
from ui.api_ui.main import create_app


class FormParser(HTMLParser):
    """Récupère les champs soumis par le navigateur sans connaître le brouillon."""

    def __init__(self) -> None:
        super().__init__()
        self.form: dict[str, list[str]] = {}
        self.select: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        name = attributes.get("name")
        value = attributes.get("value") or ""
        if tag == "input" and name and attributes.get("type") == "checkbox":
            if "checked" in attributes:
                self.form.setdefault(name, []).append(value)
        elif tag in ("input", "textarea") and name:
            self.form[name] = [value]
        if tag == "select":
            self.select = name
        if tag == "option" and self.select is not None:
            if "selected" in attributes or self.select not in self.form:
                self.form[self.select] = [value]

    def handle_endtag(self, tag: str) -> None:
        if tag == "select":
            self.select = None


def _normalize(value: str, *, suffix: Literal["!", "?"]) -> str:
    """Ajoute un signe de ponctuation."""
    return value.upper() + suffix


def _compare(left: str, right: str, *, insensitive: bool = True) -> bool:
    """Compare deux textes avec une option de casse."""
    return left.casefold() == right.casefold() if insensitive else left == right


def test_editeur_construit_un_modele_valide_avec_des_operations_personnalisees( # pylint: disable=R0915
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un utilisateur crée le document par formulaires et voit les types déclarés."""
    module_name = "test_operations_concordia"
    module = ModuleType(module_name)
    vars(module).update(TRANSFORMATIONS={"ponctuer": _normalize}, RULES={"comparer": _compare})
    monkeypatch.setitem(modules, module_name, module)
    monkeypatch.setenv("CONCORDIA_FUNCTIONS_MODULE", module_name)
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "test-editor-token")
    functions.cache_clear()
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-editor-token"})
    backend = TestClient(get_app(), headers={"Authorization": "Bearer test-editor-token"})
    saved: list[dict[str, Any]] = []

    def api(method: str, endpoint: str, **kwargs: Any) -> Any:
        if (method, endpoint) == ("POST", "/model"):
            saved.append(kwargs["json"])
            return {"id": "test"}
        response = backend.request(method, endpoint, **kwargs)
        assert response.status_code == 200, response.text
        return response.json()

    form = FormParser()
    try:
        with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
            page = client.get("/models/edit")
            assert page.status_code == 200
            form.feed(page.get_data(as_text=True))

            def submit(action: str, changes: dict[str, str | list[str]] | None = None) -> str:
                nonlocal form
                data: dict[str, str | list[str]] = {**form.form, **(changes or {})}
                page = client.post("/models/edit", data={**data, "editor_action": action},
                                   headers={"HX-Request": "true"})
                assert page.status_code == 200
                if action == "save":
                    assert page.headers["HX-Redirect"] == "/models"
                html = page.get_data(as_text=True)
                form = FormParser()
                form.feed(html)
                return html

            assert 'aria-current="step"' in submit("step:1", {"/model/name": "Titres"})
            html = submit("step:2", {"/sources/left/name": "Catalogue"})
            assert 'data-column-rows="left"' in html
            assert 'name="/sources/left/name"' not in html
            submit("refresh", {"new:left": "titre", "newtype:left": "string"})
            html = submit("step:3", {"new:right": "libelle", "use:left": ["titre"]})
            assert "Étape 4 sur 8" in html
            submit("add:/transformations")
            submit("enable:/transformations/0/input")
            submit("enable:/transformations/0/output")
            submit("add:/transformations/0/pipeline", {
                "/transformations/0/input": "titre", "/transformations/0/output": "prepare",
            })
            html = submit("refresh", {"/transformations/0/pipeline/0/operation": "ponctuer"})
            assert '<option value="?"' in html
            submit("step:4", {"/transformations/0/pipeline/0/parameters/suffix": "?"})
            submit("add:/mapping")
            submit("step:5", {"/mapping/0/id": "Titres", "/mapping/0/left": "prepare",
                              "/mapping/0/right": "libelle"})
            submit("add:/rules")
            submit("refresh", {"/rules/0/id": "Même titre", "/rules/0/mapping": "Titres",
                               "/rules/0/operation": "custom:comparer"})
            submit("step:6")
            submit("add:/decision_policy/rules")
            submit("enable:/decision_policy/rules/0/rule")
            html = submit("step:7", {"/decision_policy/rules/0/rule": "Même titre",
                                     "/decision_policy/rules/0/weight": "100"})
            assert 'name="/test_report/metrics" value="rule_usage" checked' in html
            submit("save", {"/test_report/metrics": ["rule_usage", "decision_distribution"]})

        assert saved[0]["sources"]["left"]["name"] == "Catalogue"
        assert saved[0]["sources"]["left"]["fields"] == [{"name": "titre", "type": "string"}]
        assert saved[0]["sources"]["right"]["fields"] == [{"name": "libelle", "type": "string"}]
        assert saved[0]["test_report"] == {
            "enabled": True, "metrics": ["decision_distribution", "rule_usage"],
        }
        assert saved[0]["rules"][0]["personalized"] is True
        document = ModelDocument.model_validate(saved[0])
        assert DatasetTransformer([{"titre": "bon"}], document, "left").transform() == [
            {"titre": "bon", "prepare": "BON?"}
        ]
        assert invoke(functions("RULES")["comparer"], "BON?", "bon?") is True
        assert Reconciler(
            document,
            [{"prepare": "BON?"}], [{"libelle": "bon?"}],
        ).run()[0].status == "match"
        assert catalog().rules[-1].parameters[0].schema_["type"] == "boolean"
    finally:
        functions.cache_clear()


@pytest.mark.parametrize(
    ("method", "token"),
    [("POST", ""), ("POST", "invalide"), ("PUT", ""), ("PATCH", ""), ("DELETE", "")],
)
def test_atelier_refuse_une_mutation_sans_jeton_csrf_valide(method: str, token: str) -> None:
    """Un jeton valide est requis avant de transmettre une mutation au Core."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    app.add_url_rule("/models/edit", "mutation-test", lambda: "",
                     methods=["PUT", "PATCH", "DELETE"])
    with app.test_client() as client, patch("ui.api_ui.http.api_json", return_value={}) as api:
        assert client.get("/models/edit").status_code == 200
        api.reset_mock()
        response = client.open(
            "/models/edit", method=method, data={"csrf": token},
            headers={"HX-Request": "true"},
        )
        assert response.status_code == 403
        assert "Rechargez la page." in response.get_data(as_text=True)
        api.assert_not_called()


def test_atelier_importe_et_lance_un_run_sans_saisir_d_identifiants() -> None:
    """Le formulaire associe automatiquement les fichiers aux bonnes sources."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    left = "ad372108-ce1f-4282-8cf6-3e9f793764dc"
    right = "a423dceb-86b4-4a05-aa50-729ff85a2119"
    run_id = "51fa1ece-20bd-4491-bcdd-858e632173a2"
    calls: list[tuple[str, str, dict[str, Any]]] = []

    def api(method: str, endpoint: str, service: str = "core", **kwargs: Any) -> Any:
        calls.append((service, endpoint, kwargs))
        if method == "GET":
            return [{"id": "test", "version": "1.0.0", "name": "Titres", "archived": False}]
        if service == "input":
            return {"id": left if kwargs["json"]["metadata"]["side"] == "left" else right}
        return {"id": run_id}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        response = client.get("/runs/new")
        assert b"/static/dist/htmx.min.js" in response.data
        form = FormParser()
        form.feed(response.get_data(as_text=True))
        result = client.post("/runs/new", data={
            "csrf": form.form["csrf"], "model": '["test", "1.0.0"]',
            "left": (BytesIO(b"titre\nbonjour\n"), "gauche.csv"),
            "right": (BytesIO(b'[{"libelle":"bonjour"}]'), "droite.json"),
        }, headers={"HX-Request": "true"})
    assert result.headers["HX-Redirect"] == f"/runs/{run_id}"
    assert [call[2]["json"]["metadata"]["format_file"] for call in calls[1:3]] == ["csv", "json"]
    assert calls[-1] == ("core", "/run", {"json": {
        "model_id": "test", "model_version": "1.0.0",
        "left_bronze_id": left, "right_bronze_id": right,
    }})


def test_atelier_ouvre_l_etape_qui_contient_l_erreur() -> None:
    """Une erreur de validation ramène l'utilisateur sur l'étape à corriger."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    with app.test_client() as client, patch("ui.api_ui.http.api_json",
                                            return_value={"transformations": [], "rules": []}):
        form = FormParser()
        form.feed(client.get("/models/edit").get_data(as_text=True))
        html = client.post("/models/edit", data={**form.form, "editor_action": "save"},
                           headers={"HX-Request": "true"}).get_data(as_text=True)
    assert "Étape 7 sur 8" in html
    assert "Ajoutez au moins une étape de décision." in html
