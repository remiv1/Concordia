"""Tests des commandes CLI de gestion des modèles."""
import json
import re
from pathlib import Path
from typing import Any, TextIO
from unittest.mock import Mock

import pytest
import requests
import yaml
from rich.color import Color
from rich.console import Console
from rich.text import Text
from typer.testing import CliRunner

from concordia.cli import app
from concordia.commands import _common
from concordia.commands import model as model_commands

runner = CliRunner()


@pytest.mark.parametrize(
    ("option", "filename"),
    [
        ("--yaml", "model.yml"),
        ("--json", "model.json"),
    ],
)
def test_template_formats_and_no_overwrite(tmp_path: Path, option: str, filename: str) -> None:
    """Génère le template demandé sans écraser un fichier existant."""
    result = runner.invoke(app, ["model", "template", str(tmp_path), option])
    assert result.exit_code == 0, result.output
    template = yaml.safe_load((tmp_path / filename).read_text(encoding="utf-8"))
    assert (tmp_path / "README.md").is_file()
    assert template["model"]["id"] is None
    assert template["sources"]["left"]["fields"]
    assert runner.invoke(app, ["model", "template", str(tmp_path), option]).exit_code == 1
    assert yaml.safe_load((tmp_path / filename).read_text(encoding="utf-8")) == template


def test_template_yaml_comments_and_json_guide(tmp_path: Path) -> None:
    """Fournit les mêmes données et des indications accessibles dans les deux formats."""
    yaml_dir = tmp_path / "yaml"
    json_dir = tmp_path / "json"
    yaml_dir.mkdir()
    json_dir.mkdir()
    assert runner.invoke(app, ["model", "template", str(yaml_dir), "--yaml"]).exit_code == 0
    assert runner.invoke(app, ["model", "template", str(json_dir), "--json"]).exit_code == 0
    yaml_content = (yaml_dir / "model.yml").read_text(encoding="utf-8")
    json_content = (json_dir / "model.json").read_text(encoding="utf-8")
    guide = (yaml_dir / "README.md").read_text(encoding="utf-8")
    assert guide == (json_dir / "README.md").read_text(encoding="utf-8")
    assert yaml.safe_load(yaml_content) == json.loads(json_content)
    examples = re.findall(r"```(json|yaml)\n(.*?)\n```", guide, re.DOTALL)
    assert len(examples) == 10
    for index in range(0, len(examples), 2):
        assert examples[index][0] == "json"
        assert examples[index + 1][0] == "yaml"
        assert json.loads(examples[index][1]) == yaml.safe_load(examples[index + 1][1])
    for text in (yaml_content, guide):
        for operation in (
            "default", "cast", "regex_replace", "subtract", "date_add",
            "numeric_tolerance", "string_similarity", "date_tolerance",
        ):
            assert operation in text
        for parameter in (
            "target_type", "precision", "scale", "format_", "threshold",
            "regex_flags", "equal_allowed",
        ):
            assert parameter in text
        assert "levenshtein" in text
        assert "RELATIVE" in text
        assert "AMBIGUOUS" in text
    assert "https://" not in guide
    assert "# Exemple unaire" in yaml_content
    assert "# Exemple n-aire" in yaml_content
    assert "Exemple unaire" in guide
    assert "Exemple n-aire" in guide


@pytest.mark.parametrize(
    ("option", "filename"),
    [([], "model.yml"), (["--yaml"], "model.yml"), (["--json"], "model.json")],
)
@pytest.mark.parametrize("existing_readme", [True, False])
def test_template_refuses_existing_file_without_creating_the_other(
    tmp_path: Path, option: list[str], filename: str, existing_readme: bool
) -> None:
    """Ne modifie aucun fichier et ne crée pas l'autre si l'un existe déjà."""
    existing = "README.md" if existing_readme else filename
    existing_path = tmp_path / existing
    existing_path.write_text("contenu existant", encoding="utf-8")
    result = runner.invoke(app, ["model", "template", str(tmp_path), *option])
    assert result.exit_code == 1
    assert "existe déjà" in result.stderr
    assert existing_path.read_text(encoding="utf-8") == "contenu existant"
    other = filename if existing_readme else "README.md"
    assert not (tmp_path / other).exists()


def test_json_template_reports_partial_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Signale explicitement le fichier créé si l'écriture du guide échoue."""
    original_open = Path.open

    def failing_open(
        path: Path, mode: str = "r", *, encoding: str | None = None,
        errors: str | None = None, newline: str | None = None,
    ) -> TextIO:
        if path.name == "README.md" and mode == "x":
            raise OSError("Écriture impossible")
        if mode == "x":
            return original_open(path, "x", encoding=encoding, errors=errors, newline=newline)
        return original_open(path, "r", encoding=encoding, errors=errors, newline=newline)

    monkeypatch.setattr(Path, "open", failing_open)
    result = runner.invoke(app, ["model", "template", str(tmp_path), "--json"])
    assert result.exit_code == 1
    assert "Fichiers créés ou incomplets" in result.stderr
    assert str(tmp_path / "model.json") in result.stderr
    assert (tmp_path / "model.json").exists()
    assert not (tmp_path / "README.md").exists()


def test_template_missing_resource_is_reported_without_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Signale une ressource absente avant toute création de fichier."""
    monkeypatch.setattr(
        model_commands.resources, "files", Mock(side_effect=FileNotFoundError("modèle absent"))
    )
    result = runner.invoke(app, ["model", "template", str(tmp_path), "--json"])
    assert result.exit_code == 1
    assert "Impossible de lire les ressources" in result.stderr
    assert not (tmp_path / "model.json").exists()
    assert not (tmp_path / "README.md").exists()


@pytest.mark.parametrize(
    ("options", "endpoint", "result", "expected"),
    [
        (
            [],
            "/model",
            {"id": "model-id", "dry_run": False},
            "model-id"
        ),
        (
            ["--validate"],
            "/model/validate",
            {"valid": True},
            "Modèle valide.",
        ),
        (
            ["--dry-run"],
            "/model?dry_run=true",
            {"id": "model-id", "dry_run": True},
            "model-id",
        ),
        (
            ["--validate", "--dry-run"],
            "/model?dry_run=true",
            {"id": "model-id", "dry_run": True},
            "model-id",
        ),
    ],
)
def test_create_dispatches_modes( # pylint: disable=R0913,R0917
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    options: list[str],
    endpoint: str,
    result: dict[str, Any],
    expected: str,
) -> None:
    """Envoie le document au bon endpoint selon le mode demandé."""
    model_file = tmp_path / "model.yml"
    model_file.write_text("model:\n  created_at: 2026-12-04\n", encoding="utf-8")
    request = Mock(return_value=result)
    monkeypatch.setattr(model_commands, "_request", request)
    output = runner.invoke(app, ["model", "create", str(model_file), *options])
    assert output.exit_code == 0, output.output
    assert output.stdout.strip() == expected
    request.assert_called_once_with("POST", endpoint, {"model": {"created_at": "2026-12-04"}})


@pytest.mark.parametrize(
    ("options", "method", "endpoint", "response", "expected"),
    [
        ([], "PUT", "/model", {"id": "model-id"}, "model-id"),
        (["--validate"], "POST", "/model/validate", {"valid": True}, "Modèle valide."),
        (["--dry-run"], "PUT", "/model?dry_run=true", {"id": "model-id"}, "model-id"),
        (
            ["--validate", "--dry-run"], "PUT", "/model?dry_run=true",
            {"id": "model-id"}, "model-id",
        ),
    ],
)
def test_update_dispatches_modes( # pylint: disable=R0913,R0917
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, options: list[str], method: str,
    endpoint: str, response: dict[str, Any], expected: str,
) -> None:
    """Transmet le fichier et les options de mise à jour à l'API appropriée."""
    model_file = tmp_path / "model.json"
    model_file.write_text('{"model": {"id": "model-id"}}', encoding="utf-8")
    request = Mock(return_value=response)
    monkeypatch.setattr(model_commands, "_request", request)
    output = runner.invoke(app, ["model", "update", str(model_file), *options])
    assert output.exit_code == 0, output.output
    assert output.stdout.strip() == expected
    request.assert_called_once_with(method, endpoint, {"model": {"id": "model-id"}})


def test_update_displays_missing_identifier_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Affiche le détail de l'erreur API lorsque l'identifiant manque."""
    model_file = tmp_path / "model.json"
    model_file.write_text('{"model": {}}', encoding="utf-8")
    response = Mock(spec=requests.Response)
    response.status_code = 422
    response.json.return_value = {"detail": "L'identifiant du modèle est obligatoire."}
    monkeypatch.setattr(model_commands, "service_connection", Mock(return_value=("core", "token")))
    monkeypatch.setattr(
        model_commands, "send_request", Mock(side_effect=requests.HTTPError(response=response))
    )
    result = runner.invoke(app, ["model", "update", str(model_file)])
    assert result.exit_code == 1
    assert "L'identifiant du modèle est obligatoire." in result.stderr


@pytest.mark.parametrize("content", ["[", "[]", "model: [", "value: .nan"])
def test_create_rejects_invalid_yaml(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    content: str,
) -> None:
    """Rejette les documents invalides avant toute requête."""
    model_file = tmp_path / "model.yml"
    model_file.write_text(content, encoding="utf-8")
    request = Mock()
    monkeypatch.setattr(model_commands, "_request", request)
    assert runner.invoke(app, ["model", "create", str(model_file)]).exit_code == 1
    request.assert_not_called()


def test_list_and_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Affiche les modèles et les erreurs HTTP renvoyées par le Core."""
    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {"addresses": {"core": "localhost"}, "ports": {"core": 39000}},
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value="token"),
    )
    response = Mock(spec=requests.Response)
    response.json.return_value = [
        {"id": "id", "name": "Nom", "version": "0.1.0", "status": "DRAFT", "archived": False}
    ]
    request = Mock(return_value=response)
    monkeypatch.setattr(model_commands.requests, "request", request)
    result = runner.invoke(app, ["model", "ls"])
    assert result.exit_code == 0, result.output
    for value in ("ID", "NOM", "VERSION", "STATUT", "ARCHIVÉ", "id", "Nom", "0.1.0", "DRAFT"):
        assert value in result.stdout
    assert request.call_args.kwargs["headers"] == {"Authorization": "Bearer token"}
    error_response = requests.Response()
    error_response.status_code = 409
    response.raise_for_status.side_effect = requests.HTTPError(response=error_response)
    assert "409" in runner.invoke(app, ["model", "ls"]).output


def test_list_colors_statuses(monkeypatch: pytest.MonkeyPatch) -> None:
    """Affiche chaque statut connu dans sa couleur et laisse les autres neutres."""
    statuses = {
        "DRAFT": "red",
        "TEST": "orange1",
        "SURVEY": "yellow",
        "AUTONOMOUS": "green",
        "INCONNU": None,
    }
    monkeypatch.setattr(model_commands, "_request", Mock(return_value=[
        {"id": str(index), "name": "Modèle", "version": "1", "status": status, "archived": False}
        for index, status in enumerate(statuses)
    ]))

    def color_console() -> Console:
        return Console(force_terminal=True, color_system="truecolor", markup=False, width=120)

    monkeypatch.setattr(model_commands, "console", color_console)
    result = runner.invoke(app, ["model", "ls"], color=True)

    assert result.exit_code == 0, result.output
    rendered = Text.from_ansi(result.stdout)
    for status, color_name in statuses.items():
        color = rendered.get_style_at_offset(Console(), rendered.plain.index(status)).color
        if color_name is None:
            assert color is None
        else:
            assert color is not None
            assert color.get_truecolor() == Color.parse(color_name).get_truecolor()


@pytest.mark.parametrize("option", ["--json", "--yaml"])
@pytest.mark.parametrize(
    "models",
    [
        [],
        [
            {"id": "id", "name": "[red]Modèle[/red]", "version": "0.1.0",
             "status": "DRAFT", "archived": False},
            {"id": "autre", "name": "Autre", "version": "1.0.0",
             "status": "TEST", "archived": True},
        ],
    ],
)
def test_list_exports_models(
    monkeypatch: pytest.MonkeyPatch, option: str, models: list[dict[str, object]]
) -> None:
    """Exporte une liste complète, vide ou non, sans texte supplémentaire."""
    request = Mock(return_value=models)
    monkeypatch.setattr(model_commands, "_request", request)
    result = runner.invoke(app, ["model", "ls", option])
    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    parsed = json.loads(result.stdout) if option == "--json" else yaml.safe_load(result.stdout)
    assert parsed == models
    request.assert_called_once_with("GET", "/model")


def test_list_rejects_conflicting_formats(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse les formats simultanés sans interroger le Core."""
    request = Mock()
    monkeypatch.setattr(model_commands, "_request", request)
    result = runner.invoke(app, ["model", "ls", "--json", "--yaml"])
    assert result.exit_code != 0
    assert result.stdout == ""
    request.assert_not_called()


def test_validate_affiche_toutes_les_erreurs_sans_donnees(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Présente les diagnostics du Core sans exposer les données transmises."""
    model_file = tmp_path / "model.yml"
    model_file.write_text("model: {name: secret}\n", encoding="utf-8")
    def service_connection(_service: str) -> tuple[str, str]:
        return "http://core", "token"

    monkeypatch.setattr(model_commands, "service_connection", service_connection)
    response = requests.Response()
    response.status_code = 422
    response._content = ( # type: ignore # pylint: disable=W0212
        b'{"detail": [{"loc": ["body", "transformations", 0, "input"], '
        b'"msg": "Champ absent", "input": {"name": "secret"}}, '
        b'{"loc": ["body", "decision_policy", "rules", 0], "msg": "Regle inconnue"}]}'
    )
    monkeypatch.setattr(
        model_commands, "send_request", Mock(side_effect=requests.HTTPError(response=response))
    )
    result = runner.invoke(app, ["model", "create", str(model_file), "--validate"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "transformations[0].input : Champ absent" in result.stderr
    assert "decision_policy.rules[0] : Regle inconnue" in result.stderr
    assert "secret" not in result.output


_VALIDATION_CASES: list[tuple[object, str]] = [
    (None, "Modèle invalide : détails de validation indisponibles."),
    ([], "Modèle invalide : détails de validation indisponibles."),
    (
        ["invalide", {}, {"msg": 1, "loc": []}, {"msg": "erreur", "loc": None}],
        "Modèle invalide : détails de validation indisponibles.",
    ),
    (
        [
            None,
            {"msg": "Document invalide", "loc": ["body"]},
            {"msg": "Champ absent", "loc": ["body", "items", 0, "name"]},
            {"msg": "Chemin vide", "loc": ["body", "", "field"]},
        ],
        "Modèle invalide :\n"
        "- document : Document invalide\n"
        "- items[0].name : Champ absent\n"
        "- .field : Chemin vide",
    ),
]


@pytest.mark.parametrize(("detail", "expected"), _VALIDATION_CASES)
def test_validate_formate_diagnostics_et_repli(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, detail: object, expected: str
) -> None:
    """Conserve les diagnostics exploitables et signale les détails indisponibles."""
    model_file = tmp_path / "model.yml"
    model_file.write_text("model: {}\n", encoding="utf-8")
    response = Mock(spec=requests.Response)
    response.status_code = 422
    response.json.return_value = {"detail": detail}
    monkeypatch.setattr(model_commands, "service_connection", Mock(return_value=("core", "token")))
    monkeypatch.setattr(
        model_commands, "send_request", Mock(side_effect=requests.HTTPError(response=response))
    )

    result = runner.invoke(app, ["model", "create", str(model_file), "--validate"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == expected + "\n"


def test_outputs_preserve_external_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Conserve les identifiants, chemins et noms contenant du balisage Rich."""
    identifier = "[red]" + "a" * 100 + "[/red]"
    monkeypatch.setattr(model_commands, "_request", Mock(return_value={"id": identifier}))
    model_file = tmp_path / "model.yml"
    model_file.write_text("model: {}\n", encoding="utf-8")
    result = runner.invoke(app, ["model", "create", str(model_file)])
    assert result.exit_code == 0, result.output
    assert result.stdout == f"{identifier}\n"
    assert result.stderr == ""

    directory = tmp_path / "[green]"
    directory.mkdir()
    result = runner.invoke(app, ["model", "template", str(directory)])
    assert result.exit_code == 0, result.output
    assert result.stdout == f"{directory / 'model.yml'}\n{directory / 'README.md'}\n"

    monkeypatch.setattr(model_commands, "_request", Mock(return_value=[
        {"id": "id", "name": "[red]Nom[/red]", "version": "1", "status": "DRAFT",
         "archived": False}
    ]))
    result = runner.invoke(app, ["model", "ls"])
    assert result.exit_code == 0, result.output
    assert "[red]Nom[/red]" in result.stdout


def test_template_defaults_to_yaml_and_rejects_both_formats(tmp_path: Path) -> None:
    """Le format par défaut est YAML et les options sont exclusives."""
    assert runner.invoke(
        app,
        ["model", "template", str(tmp_path), "--json", "--yaml"]
    ).exit_code != 0
    assert runner.invoke(app, ["model", "template", str(tmp_path)]).exit_code == 0
    assert (tmp_path / "model.yml").exists()


def test_create_accepts_json_and_rejects_invalid_json(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Accepte JSON valide et rejette JSON invalide sans requête supplémentaire."""
    model_file = tmp_path / "model.json"
    model_file.write_text('{"model": {"id": "id"}}', encoding="utf-8")
    request = Mock(return_value={"id": "id"})
    monkeypatch.setattr(model_commands, "_request", request)
    assert runner.invoke(app, ["model", "create", str(model_file)]).exit_code == 0
    model_file.write_text('{"model":', encoding="utf-8")
    assert runner.invoke(app, ["model", "create", str(model_file)]).exit_code == 1
    request.assert_called_once()


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (requests.Timeout(), "Délai dépassé"),
        (requests.ConnectionError(), "injoignable")
    ],
)
def test_request_connection_errors(
    monkeypatch: pytest.MonkeyPatch, failure: Exception, message: str) -> None:
    """Les erreurs de connexion sont présentées sans trace Python."""
    monkeypatch.setattr(
        _common,
        "load_config",
        lambda: {"addresses": {}, "ports": {"core": 39000}},
    )
    monkeypatch.setattr(
        _common,
        "get_token",
        Mock(return_value="token"),
    )
    monkeypatch.setattr(
        model_commands.requests,
        "request",
        Mock(side_effect=failure),
    )
    result = runner.invoke(app, ["model", "ls"])
    assert result.exit_code == 1
    assert message in result.output


def test_missing_token_and_invalid_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rejette l'absence de token et une réponse Core mal formée."""
    monkeypatch.setattr(_common, "get_token", Mock(return_value=None))
    assert "token standard" in runner.invoke(app, ["model", "ls"]).output
    monkeypatch.setattr(model_commands, "_request", Mock(return_value={"invalid": True}))
    result = runner.invoke(app, ["model", "ls"])
    assert result.exit_code == 1
    assert "Réponse invalide" in result.output


@pytest.mark.parametrize("option", ["--json", "--yaml"])
def test_get_exports_complete_document_without_extra_output(
    monkeypatch: pytest.MonkeyPatch, option: str
) -> None:
    """Exporte le document complet sur stdout sans sortie supplémentaire."""
    document: dict[str, object] = {
        "model": {"id": "id", "version": "0.10.0", "name": "Modèle"}, "rules": []
    }
    request = Mock(return_value={"versions": ["0.9.0", "0.10.0"], "document": document})
    monkeypatch.setattr(model_commands, "_request", request)
    result = runner.invoke(app, ["model", "get", "id", option])
    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    parsed = json.loads(result.stdout) if option == "--json" else yaml.safe_load(result.stdout)
    assert parsed == document
    request.assert_called_once_with("GET", "/model/id")


def test_get_rich_and_explicit_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """Affiche le document avec Rich et transmet la version explicitement choisie."""
    document = {"model": {"id": "id", "version": "1.0.0", "name": "[red]Nom[/red]"}}
    request = Mock(return_value={"versions": ["1.0.0"], "document": document})
    monkeypatch.setattr(model_commands, "_request", request)
    result = runner.invoke(app, ["model", "get", "id", "--version", "1.0.0"])
    assert result.exit_code == 0, result.output
    assert "[red]Nom[/red]" in result.stdout
    request.assert_called_once_with("GET", "/model/id?version=1.0.0")


def test_get_interactive_version_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le choix interactif ne pollue pas la sortie JSON."""
    latest = {"model": {"id": "id", "version": "0.10.0"}}
    selected = {"model": {"id": "id", "version": "0.9.0"}}
    def request_model(_method: str, path: str) -> dict[str, Any]:
        monkeypatch.setattr(model_commands.sys.stdin, "isatty", lambda: True)
        document = selected if "?" in path else latest
        return {"versions": ["0.9.0", "0.10.0"], "document": document}

    request = Mock(side_effect=request_model)
    monkeypatch.setattr(model_commands, "_request", request)
    result = runner.invoke(app, ["model", "get", "id", "--json"], input="0.9.0\n")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == selected
    assert "Choisissez une version" in result.stderr
    assert request.call_args_list[1].args == ("GET", "/model/id?version=0.9.0")


def test_get_rejects_conflicting_formats_and_invalid_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rejette les formats incompatibles et les réponses incomplètes du Core."""
    request = Mock(return_value={"versions": [], "document": {}})
    monkeypatch.setattr(model_commands, "_request", request)
    result = runner.invoke(app, ["model", "get", "id", "--json", "--yaml"])
    assert result.exit_code != 0
    request.assert_not_called()
    result = runner.invoke(app, ["model", "get", "id", "--json"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Réponse invalide" in result.stderr


def test_get_not_found_reports_error_on_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un modèle introuvable ne produit aucun document sur stdout."""
    monkeypatch.setattr(model_commands, "service_connection", Mock(return_value=("core", "token")))
    response = requests.Response()
    response.status_code = 404
    response._content = b'{"detail": "Modele introuvable."}' # type: ignore # pylint: disable=W0212
    monkeypatch.setattr(
        model_commands, "send_request", Mock(side_effect=requests.HTTPError(response=response))
    )
    result = runner.invoke(app, ["model", "get", "absent", "--yaml"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "404" in result.stderr
