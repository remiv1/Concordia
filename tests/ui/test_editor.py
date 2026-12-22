"""Vérifie le parcours de création visuelle et le catalogue des opérations."""
from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
from sys import modules
from types import ModuleType
from typing import Any, Literal, cast
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Table, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from api_core.main import get_app
from conf.database import get_session
from functions.catalog import catalog
from functions.transformation.dataset import DatasetTransformer
from functions.reconciliation import Reconciler
from models.contracts.model import ModelDocument
from models.database.model import Model, ModelVersion
from personalized.registry import functions, invoke
from ui.api_ui import editor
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


def test_editeur_propose_les_algorithmes_de_similarite() -> None:
    """Le catalogue Core permet de sélectionner chaque algorithme dans l'éditeur."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    document = editor.new_model()
    document["mapping"] = [{"id": "libelle", "left": "gauche", "right": "droite"}]
    document["rules"] = [{
        "id": "similaire", "mapping": "libelle", "operation": "string_similarity",
        "parameters": {"threshold": 0.8, "algorithm": "levenshtein"},
    }]

    def api(method: str, endpoint: str, *, params: dict[str, Any] | None = None) -> Any:
        if endpoint == "/model/operations":
            return catalog().model_dump()
        assert (method, endpoint) == ("GET", "/model/exemple")
        assert params == {"version": None}
        return {"document": document}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        form = FormParser()
        form.feed(client.get("/models/edit?id=exemple").get_data(as_text=True))
        page = client.post("/models/edit", data={**form.form, "editor_action": "step:5"})
        html = page.get_data(as_text=True)
        assert page.status_code == 200
        assert 'name="/rules/0/parameters/algorithm"' in html
        for value, label in [
            ("levenshtein", "Levenshtein"),
            ("jaro_winkler", "Jaro-Winkler"),
            ("token_set_ratio", "Token Set Ratio"),
        ]:
            assert f'<option value="{value}"' in html
            assert label in html
        form = FormParser()
        form.feed(html)
        page = client.post("/models/edit", data={
            **form.form, "editor_action": "refresh",
            "/rules/0/parameters/algorithm": "jaro_winkler",
        })
        assert '<option value="jaro_winkler" selected>' in page.get_data(as_text=True)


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


def test_editeur_archive_un_modele_autonome_sans_changer_sa_date() -> None:
    """L'éditeur ne modifie pas les métadonnées lors de l'archivage seul."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    document = editor.new_model()
    document["model"].update(id="autonome", name="Autonome", status="AUTONOMOUS")
    document["model"]["metadata"]["updated_at"] = "2020-01-01"
    document["decision_policy"]["rules"] = [{"rule": "r", "weight": 100}]
    saved: list[dict[str, Any]] = []

    def api(method: str, endpoint: str, **kwargs: Any) -> Any:
        if endpoint == "/model/operations":
            return catalog().model_dump()
        if (method, endpoint) == ("GET", "/model/autonome"):
            return {"document": deepcopy(document)}
        if (method, endpoint) == ("PUT", "/model"):
            saved.append(kwargs["json"])
        return {"valid": True}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        form = FormParser()
        page = client.get("/models/edit?id=autonome").get_data(as_text=True)
        assert "lecture seule" in page
        assert 'value="archive"' in page
        form.feed(page)
        response = client.post("/models/edit", data={
            **form.form, "editor_action": "archive", "/model/name": "Nom non autorisé",
        })
    assert response.status_code == 303
    assert saved[0]["model"]["archived"] is True
    assert saved[0]["model"]["name"] == "Autonome"
    assert saved[0]["model"]["metadata"]["updated_at"] == "2020-01-01"


def test_editeur_refuse_archivage_autonome_devenu_obsolete() -> None:
    """Un archivage ouvert avant une nouvelle version ne modifie pas celle-ci."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    document = editor.new_model()
    document["model"].update(id="exemple", name="Exemple", status="AUTONOMOUS")
    latest = deepcopy(document)
    latest["model"]["version"] = "1.0.1"

    def api(method: str, endpoint: str, **kwargs: Any) -> Any:
        if endpoint == "/model/operations":
            return catalog().model_dump()
        assert (method, endpoint) == ("GET", "/model/exemple")
        return {"document": deepcopy(document if "params" in kwargs else latest)}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api) as mocked:
        form = FormParser()
        form.feed(client.get("/models/edit?id=exemple&version=1.0.0").get_data(as_text=True))
        response = client.post("/models/edit", data={**form.form, "editor_action": "archive"})
        assert "n&#39;est plus disponible" in response.get_data(as_text=True)
        assert all(call.args[0] != "PUT" for call in mocked.call_args_list)


@pytest.mark.parametrize(("status", "archived"), [
    ("TEST", True), ("AUTONOMOUS", False), ("AUTONOMOUS", True),
])
def test_editeur_consulte_les_versions_immuables_sans_les_modifier(
    status: str, archived: bool,
) -> None:
    """Les champs restent consultables et les mutations soumises sont refusées."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    document = editor.new_model()
    document["model"].update(id="exemple", name="Original", status=status, archived=archived)
    document["sources"]["left"]["fields"] = [{"name": "titre", "type": "string"}]

    def api(method: str, endpoint: str, **kwargs: Any) -> Any: # pylint: disable=W0613
        if endpoint == "/model/operations":
            return catalog().model_dump()
        assert (method, endpoint) == ("GET", "/model/exemple")
        return {"document": deepcopy(document)}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api) as mocked:
        page = client.get("/models/edit?id=exemple")
        html = page.get_data(as_text=True)
        assert "lecture seule" in html
        assert 'value="Original" readonly' in html
        assert 'name="/model/status"  disabled' in html
        assert 'value="save"' not in html
        assert ('value="archive"' in html) == (status == "AUTONOMOUS" and not archived)
        assert "/models/new-version?id=exemple&amp;version=1.0.0" in html
        form = FormParser()
        form.feed(html)
        response = client.post("/models/edit", data={
            **form.form, "editor_action": "step:2", "/model/name": "Altéré",
        })
        columns = response.get_data(as_text=True)
        assert 'data-column-rows=' not in columns
        assert 'value="titre" checked disabled' in columns
        form = FormParser()
        form.feed(columns)
        response = client.post("/models/edit", data={**form.form, "editor_action": "step:0"})
        assert 'value="Original" readonly' in response.get_data(as_text=True)
        form = FormParser()
        form.feed(response.get_data(as_text=True))
        response = client.post("/models/edit", data={
            **form.form, "editor_action": "save", "/model/name": "Altéré",
        })
        assert response.status_code == 409
        assert "lecture seule" in response.get_data(as_text=True)
        assert all(call.args[0] != "PUT" for call in mocked.call_args_list)


@pytest.mark.parametrize(("status", "archived"), [("TEST", True), ("AUTONOMOUS", False)])
def test_atelier_prepare_et_enregistre_une_nouvelle_version(status: str, archived: bool) -> None:
    """Le parcours préremplit la successeure sans modifier la version de départ."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    document = editor.new_model()
    document["model"].update(
        id="exemple", name="Exemple", version="1.2.3", status=status, archived=archived,
    )
    document["decision_policy"]["rules"] = [{"rule": "r", "weight": 100}]
    initial = deepcopy(document)
    writes: list[dict[str, Any]] = []

    def api(method: str, endpoint: str, **kwargs: Any) -> Any:
        if endpoint == "/model/operations":
            return catalog().model_dump()
        if (method, endpoint) == ("GET", "/model/exemple"):
            return {"document": deepcopy(document)}
        if (method, endpoint) == ("PUT", "/model"):
            writes.append(kwargs)
        return {"valid": True}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        response = client.get("/models/new-version?id=exemple")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert "Créer une nouvelle version" in html
        assert "À partir de la version 1.2.3" in html
        form = FormParser()
        form.feed(html)
        assert form.form["/model/version"] == ["1.2.4"]
        assert form.form["/model/status"] == [status]
        assert form.form["/model/archived"] == ["false"]
        validation = client.post("/models/edit", data={**form.form, "editor_action": "validate"})
        assert "Le modèle est valide." in validation.get_data(as_text=True)
        form = FormParser()
        form.feed(validation.get_data(as_text=True))
        saved = client.post("/models/edit", data={**form.form, "editor_action": "save"})
        assert saved.status_code == 303
        assert saved.headers["Location"] == "/models"

    assert writes[0]["params"] == {"base_version": "1.2.3", "dry_run": True}
    assert writes[1]["params"] == {"base_version": "1.2.3"}
    assert writes[1]["json"]["model"]["version"] == "1.2.4"
    assert writes[1]["json"]["model"]["archived"] is False
    assert writes[1]["json"]["decision_policy"] == initial["decision_policy"]
    assert document == initial


def test_atelier_affiche_le_conflit_de_version_sans_perdre_le_brouillon() -> None:
    """Une version concurrente refuse l'enregistrement et conserve la saisie."""
    from ui.api_ui.http import APIError # pylint: disable=C0415

    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    document = editor.new_model()
    document["model"].update(id="exemple", name="Exemple", status="TEST")
    document["decision_policy"]["rules"] = [{"rule": "r", "weight": 100}]

    def api(method: str, endpoint: str, **kwargs: Any) -> Any: # pylint: disable=W0613
        if endpoint == "/model/operations":
            return catalog().model_dump()
        if (method, endpoint) == ("GET", "/model/exemple"):
            return {"document": deepcopy(document)}
        if (method, endpoint) == ("PUT", "/model"):
            raise APIError(409, ["La version de départ n'est plus la dernière."])
        return {"valid": True}

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        form = FormParser()
        form.feed(client.get("/models/new-version?id=exemple").get_data(as_text=True))
        response = client.post("/models/edit", data={
            **form.form, "/model/name": "Nom saisi", "editor_action": "save",
        })
        html = response.get_data(as_text=True)
        assert "La version de départ n&#39;est plus la dernière." in html
        assert 'value="Nom saisi"' in html
        assert "À partir de la version 1.0.0" in html


@pytest.mark.parametrize(("status", "archived"), [("TEST", True), ("AUTONOMOUS", False)])
def test_creation_de_version_ui_et_core(
    status: str, archived: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La vérification puis l'enregistrement UI conservent l'historique dans le Core."""
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", "test-token")
    engine = create_engine(
        "sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
    )
    cast(Table, Model.__table__).create(engine)
    cast(Table, ModelVersion.__table__).create(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    core = get_app()

    def override_session() -> Iterator[Session]:
        with sessions() as session:
            yield session

    core.dependency_overrides[get_session] = override_session
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    fixture = Path(__file__).parents[1] / "fixtures" / "reconciliation" / "cases.json"
    document = json.loads(fixture.read_text(encoding="utf-8"))["model"]
    document["model"].update(status=status, archived=archived)
    try:
        with TestClient(core, headers={"Authorization": "Bearer test-token"}) as backend:
            assert backend.post("/model", json=document).status_code == 201
            original = backend.get("/model/colis-lots").json()["document"]

            def api(method: str, endpoint: str, **kwargs: Any) -> Any:
                response = backend.request(method, endpoint, **kwargs)
                assert response.is_success, response.text
                return response.json()

            with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
                library = client.get("/models").get_data(as_text=True)
                assert "/models/new-version?id=colis-lots" in library
                form = FormParser()
                form.feed(client.get("/models/new-version?id=colis-lots").get_data(as_text=True))
                version = "1.1.0" if status == "AUTONOMOUS" else "1.0.1"
                next_status = "DRAFT" if status == "AUTONOMOUS" else status
                moved = client.post("/models/edit", data={
                    **form.form, "editor_action": "step:1",
                    "/model/version": version, "/model/status": next_status,
                    "/model/name": "Nom de la version récente",
                })
                form = FormParser()
                form.feed(moved.get_data(as_text=True))
                returned = client.post(
                    "/models/edit",
                    data={**form.form, "editor_action": "step:0"},
                )
                form = FormParser()
                form.feed(returned.get_data(as_text=True))
                assert form.form["/model/version"] == [version]
                assert form.form["/model/status"] == [next_status]
                checked = client.post("/models/edit", data={
                    **form.form, "editor_action": "validate",
                })
                assert "Le modèle est valide." in checked.get_data(as_text=True)
                assert backend.get("/model/colis-lots").json()["document"] == original
                form = FormParser()
                form.feed(checked.get_data(as_text=True))
                saved = client.post("/models/edit", data={**form.form, "editor_action": "save"})
                assert saved.status_code == 303
            latest = backend.get("/model/colis-lots").json()["document"]
            previous = backend.get("/model/colis-lots?version=1.0.0").json()["document"]
            assert latest["model"]["version"] == version
            assert latest["model"]["status"] == next_status
            assert latest["model"]["archived"] is False
            original["model"]["archived"] = True
            assert previous == original
            with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
                library = client.get("/models").get_data(as_text=True)
                assert "/models/new-version?id=colis-lots&amp;version=1.0.0" in library
                old = client.get("/models/new-version?id=colis-lots&version=1.0.0")
                html = old.get_data(as_text=True)
                assert (
                    f"Contenu repris de la version 1.0.0 ; la dernière version est {version}."
                    in html
                )
                form = FormParser()
                form.feed(html)
                assert form.form["/model/name"] == [original["model"]["name"]]
                assert form.form["/model/status"] == [next_status]
                successor = version.rsplit(".", 1)[0] + ".1" if version == "1.1.0" else "1.0.2"
                assert form.form["/model/version"] == [successor]
                saved = client.post("/models/edit", data={**form.form, "editor_action": "save"})
                assert saved.status_code == 303
            latest = backend.get("/model/colis-lots").json()["document"]
            assert latest["model"]["version"] == successor
            assert latest["model"]["name"] == original["model"]["name"]
            assert backend.get("/model/colis-lots?version=1.0.0").json()["document"] == original
    finally:
        core.dependency_overrides.clear()
        engine.dispose()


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
            return [
                {"id": "test", "version": "1.0.0", "name": "Titres",
                 "status": "TEST", "archived": False},
                {"id": "test", "version": "2.0.0", "name": "Titres",
                 "status": "SURVEY", "archived": False},
            ]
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
    input_calls = [call for call in calls if call[1] == "/input/submit"]
    assert [call[2]["json"]["metadata"]["format_file"] for call in input_calls] == ["csv", "json"]
    assert calls[-1] == ("core", "/run", {"json": {
        "model_id": "test", "model_version": "1.0.0",
        "left_bronze_id": left, "right_bronze_id": right,
    }})


@pytest.mark.parametrize(("status", "archived"), [("DRAFT", False), ("TEST", True)])
def test_atelier_refuse_un_modele_inutilisable(status: str, archived: bool) -> None:
    """Le formulaire et l'action POST excluent les versions DRAFT ou archivées."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    models = [
        {
            "id": "brouillon",
            "version": "1.0.0",
            "name": "Brouillon",
            "status": status,
            "archived": archived,
        },
        {
            "id": "utilisable",
            "version": "1.0.0",
            "name": "Utilisable",
            "status": "TEST",
            "archived": False,
        },
    ]
    calls: list[tuple[str, str]] = []

    def api(method: str, endpoint: str, service: str = "core", **kwargs: Any) -> Any: # pylint: disable=W0613
        calls.append((method, endpoint))
        return models

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        page = client.get("/runs/new")
        assert "brouillon" not in page.get_data(as_text=True)
        form = FormParser()
        form.feed(page.get_data(as_text=True))
        result = client.post("/runs/new", data={
            "csrf": form.form["csrf"],
            "model": '["brouillon", "1.0.0"]',
            "left": (BytesIO(b"a\n1\n"), "gauche.csv"),
            "right": (BytesIO(b"a\n1\n"), "droite.csv"),
        })

    assert result.status_code == 422
    assert "utilisable" in result.get_data(as_text=True)
    assert all(endpoint != "/run" for _, endpoint in calls)


def test_atelier_regroupe_les_versions_des_modeles() -> None:
    """Les cartes et la sélection regroupent les versions selon leur identifiant."""
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})
    versions = [
        {"id": "alpha", "name": "Alpha", "version": version, "status": "active",
         "archived": version == "2.0.0"}
        for version in ("1.9.0", "2.0.0", "1.10.0")
    ] + [
        {"id": f"modele-{index}", "name": "Alpha" if index == 0 else f"Modèle {index}",
         "version": "1.0.0", "status": "active", "archived": False}
        for index in range(39)
    ]

    class ModelOptions(HTMLParser):
        """Parse les options de modèle regroupées par optgroup."""
        def __init__(self) -> None:
            super().__init__()
            self.groups: list[tuple[str | None, list[list[str]]]] = []

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            attributes = dict(attrs)
            if tag == "optgroup":
                self.groups.append((attributes.get("label"), []))
            elif tag == "option" and self.groups:
                self.groups[-1][1].append(json.loads(attributes["value"] or ""))

    with app.test_client() as client, patch("ui.api_ui.http.api_json", return_value=versions):
        library = client.get("/models").get_data(as_text=True)
        form = client.get("/runs/new").get_data(as_text=True)

    assert library.count('<article class="panel padded">') == 40
    alpha_card = next(card for card in library.split("<article") if 'id=alpha&amp;version=' in card)
    assert "3 versions" in alpha_card
    assert "Archivé" in alpha_card
    assert alpha_card.index("version=2.0.0") < alpha_card.index("version=1.10.0")
    assert alpha_card.index("version=1.10.0") < alpha_card.index("version=1.9.0")
    assert "<details>" in alpha_card

    parser = ModelOptions()
    parser.feed(form)
    assert len(parser.groups) == 40
    assert parser.groups[0] == ("Alpha", [["alpha", "1.10.0"], ["alpha", "1.9.0"]])
    assert parser.groups[1] == ("Alpha", [["modele-0", "1.0.0"]])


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
