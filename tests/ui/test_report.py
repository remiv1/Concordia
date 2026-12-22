"""Vérifie les rapports visuels et leurs téléchargements."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import pytest

from ui.api_ui.main import create_app
from ui.api_ui.report import build_report, markdown, pdf as report_pdf, sorted_decisions


@pytest.fixture
def report_data() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Fournit un run et des candidats publiés de statuts différents."""
    run = {
        "id": str(uuid4()), "model_id": "modele", "model_version": "1.0.0",
        "status": "completed", "error": None,
        "left_bronze_id": str(uuid4()), "right_bronze_id": str(uuid4()),
    }
    results = {
        "matches": 1, "ambiguous": 0, "unmatched_left": [], "unmatched_right": [],
        "decisions": [{
            "status": "match", "score": "85", "left": [1], "right": [1],
            "rule_results": {"montant": "passed"}, "left_operations": [],
            "right_operations": [],
            "thresholds": {"match": 85, "ambiguous": 65},
            "score_details": [{
                "rules": ["montant"], "logic": None, "weight": "100",
                "contribution": "85", "evaluated": True, "condition_met": True, "stop": True,
            }],
        }],
        "below_threshold": [{
            "status": "below_threshold", "score": "10", "left": [2], "right": [2],
            "rule_results": {"montant": "failed", "date": "not_evaluable"},
            "left_operations": [], "right_operations": [],
            "thresholds": {"match": 85, "ambiguous": 65},
            "score_details": [{
                "rules": ["montant", "date"], "logic": "and", "weight": "20",
                "contribution": "10", "evaluated": True, "condition_met": False, "stop": True,
            }, {
                "rules": ["libelle"], "logic": None, "weight": "30",
                "contribution": "0", "evaluated": False, "condition_met": None, "stop": False,
            }],
        }],
    }
    settings = {"model_status": "TEST", "rule_ids": ["date", "montant", "libelle"],
                "test_report": {"enabled": True, "metrics": [
        "decision_distribution", "deterministic_coverage", "rule_usage", "score_distribution",
    ]}}
    return run, results, settings


def test_indicateurs_et_resultats_vides(
    report_data: tuple[dict[str, Any], dict[str, Any], dict[str, Any]], # pylint: disable=W0621
) -> None:
    """Les indicateurs comptent les candidats publiés et supportent l'absence de données."""
    run, results, settings = report_data
    result = build_report(run, results, settings)
    assert result is not None
    assert result.sections[0].rows == [
        ("Concordance", 1), ("Ambiguïté", 0), ("Sous le seuil", 1),
    ]
    assert result.sections[1].rows == [("Arrêtés", 1), ("Autres", 1)]
    assert "1/2 (50.0 %)" in result.sections[1].description
    assert result.sections[2].rows == [("date", 1), ("libelle", 0), ("montant", 2)]
    assert result.sections[3].rows == [
        ("Score >= seuil de validation", 1),
        ("Score >= seuil d'ambiguïté et < seuil de validation", 0),
        ("Score < seuil d'ambiguïté", 1),
    ]
    empty: dict[str, Any] = {**results, "decisions": [], "below_threshold": []}
    empty_report = build_report(run, empty, settings)
    assert empty_report is not None
    assert "non calculable" in empty_report.sections[1].description
    assert empty_report.sections[2].rows == [("date", 0), ("libelle", 0), ("montant", 0)]
    results["decisions"][0]["score_details"] = None
    old_report = build_report(run, results, settings)
    assert old_report is not None
    assert "Indisponible" in old_report.sections[1].message


def test_rapport_conserve_la_decision_automatique_et_la_resolution_humaine(
    report_data: tuple[dict[str, Any], dict[str, Any], dict[str, Any]], # pylint: disable=W0621
) -> None:
    """Les rapports gardent la proposition et présentent la justification humaine."""
    run, results, settings = deepcopy(report_data)
    original = results["decisions"][0]
    original.update(status="ambiguous", score="40", review={
        "action": "confirm", "reason": "Référence vérifiée",
    })
    results["decisions"].append({
        **deepcopy(original), "score": "90", "left": [3], "review": None,
    })
    assert [decision.candidate_index for decision in sorted_decisions(results)] == [1, 0, None]
    result = build_report(run, results, settings)
    assert result is not None
    text = markdown(result).decode()
    assert "Ambiguïté · 40.00 points" in text
    assert "Décision humaine : Confirmée" in text
    assert "Justification : Référence vérifiée" in text
    data = report_pdf(result)
    assert b"D\\351cision humaine : Confirm\\351e" in data
    assert b"Justification : R\\351f\\351rence v\\351rifi\\351e" in data


def test_tranches_et_tri_utilisent_les_scores_et_seuils_exacts(
    report_data: tuple[dict[str, Any], dict[str, Any], dict[str, Any]], # pylint: disable=W0621
) -> None:
    """Les bornes sont inclusives et les anciens scores ne sont pas classés arbitrairement."""
    run, results, settings = deepcopy(report_data)
    sample = results["decisions"][0]
    candidates: list[dict[str, Any]] = []
    for line, score, thresholds in [
        (1, "9", {"match": 85, "ambiguous": 65}),
        (2, "85", {"match": 85, "ambiguous": 65}),
        (3, "65", {"match": 85, "ambiguous": 65}),
        (4, "84.999", {"match": 85, "ambiguous": 65}),
        (5, "10", None),
        (6, "9.999", {"match": 10, "ambiguous": 0}),
        (7, "10", {"match": 10, "ambiguous": 0}),
    ]:
        candidates.append({**sample, "left": [line], "score": score, "thresholds": thresholds})
    results["decisions"] = candidates
    results["below_threshold"] = []
    result = build_report(run, results, settings)
    assert result is not None
    assert result.sections[3].rows == [
        ("Score >= seuil de validation", 2),
        ("Score >= seuil d'ambiguïté et < seuil de validation", 3),
        ("Score < seuil d'ambiguïté", 1),
        ("Seuils indisponibles", 1),
    ]
    assert [item.left[0] for item in result.decisions] == [2, 4, 3, 5, 7, 6, 1]
    assert [item.score for item in result.decisions] == [
        "85.00", "85.00", "65.00", "10.00", "10.00", "10.00", "9.00",
    ]


@pytest.mark.parametrize(("status", "enabled", "visible"), [
    ("TEST", True, True), ("SURVEY", True, True),
    ("DRAFT", True, False), ("AUTONOMOUS", True, False), ("TEST", False, False),
])
def test_rapport_selon_statut_et_activation(
    report_data: tuple[dict[str, Any], dict[str, Any], dict[str, Any]], # pylint: disable=W0621
    status: str, enabled: bool, visible: bool,
) -> None:
    """Seuls les modèles TEST ou SURVEY avec rapport activé produisent un rapport."""
    run, results, settings = report_data
    settings["model_status"] = status
    settings["test_report"]["enabled"] = enabled
    assert (build_report(run, results, settings) is not None) is visible


def _verifie_rapport_html(html: str) -> None:
    assert "Répartition des décisions" in html
    assert "Utilisation de chaque règle" in html
    assert "Répartition des scores" in html
    assert html.index("Sous le seuil · 10.00 points") < html.index("Concordance · 9.88 points")
    assert "montant AND date" in html
    assert "10.00 / 20.00 points" in html
    assert "9.88 / 100.00 points" in html
    assert "Non évaluée" in html
    assert 'value="markdown"' in html
    assert "<progress" in html


def _verifie_rapport_markdown(text: str) -> None:
    assert "| montant | 2 |" in text
    assert "| Sous le seuil | 1 |" in text
    assert "Répartition des scores" in text
    assert "| Score >= seuil de validation | 0 |" in text
    assert "| Score < seuil d'ambiguïté | 2 |" in text
    assert text.index("Sous le seuil · 10.00 points") < text.index("Concordance · 9.88 points")
    assert "| montant AND date | 10.00 / 20.00 points |" in text
    assert "| montant | 9.88 / 100.00 points |" in text
    assert "| libelle | Non évaluée |" in text


def test_affichage_et_telechargements(
    report_data: tuple[dict[str, Any], dict[str, Any], dict[str, Any]], # pylint: disable=W0621
) -> None:
    """L'écran et les deux formats utilisent les mêmes indicateurs sélectionnés."""
    run, results, settings = deepcopy(report_data)
    settings["test_report"]["metrics"] = [
        "decision_distribution", "rule_usage", "score_distribution",
    ]
    results["decisions"][0]["score"] = "9.876"
    results["decisions"][0]["score_details"][0]["contribution"] = "9.876"
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key", "CORE_TOKEN": "test-token"})

    def api(method: str, path: str) -> dict[str, Any]:
        assert method == "GET"
        return {
            f"/run/{run['id']}": run,
            f"/run/{run['id']}/results": results,
            f"/run/{run['id']}/report-settings": settings,
        }[path]

    with app.test_client() as client, patch("ui.api_ui.http.api_json", side_effect=api):
        page = client.get(f"/runs/{run['id']}")
        html = page.get_data(as_text=True)
        assert page.status_code == 200
        _verifie_rapport_html(html)
        markdown_response = client.get(f"/runs/{run['id']}/report")
        assert markdown_response.mimetype == "text/markdown"
        assert markdown_response.headers["Content-Disposition"].endswith('.md"')
        text = markdown_response.get_data(as_text=True)
        _verifie_rapport_markdown(text)
        pdf = client.get(f"/runs/{run['id']}/report?format=pdf")
        assert pdf.mimetype == "application/pdf"
        assert pdf.headers["Content-Disposition"].endswith('.pdf"')
        assert pdf.data.startswith(b"%PDF-")
        assert b"montant : 2" in pdf.data
        assert b"Sous le seuil : 1" in pdf.data
        assert b"montant AND date : 10.00 / 20.00 points" in pdf.data
        assert b"montant : 9.88 / 100.00 points" in pdf.data
        assert pdf.data.index(b"10.00 points") < pdf.data.index(b"9.88 points")
        assert client.get(f"/runs/{run['id']}/report?format=csv").status_code == 422
        results["decisions"][0]["thresholds"] = None
        results["decisions"][0]["score_details"] = None
        legacy = client.get(f"/runs/{run['id']}").get_data(as_text=True)
        assert "Seuils indisponibles" in legacy
        assert "Détails des scores indisponibles." in legacy
        assert "Détails des scores indisponibles." in client.get(
            f"/runs/{run['id']}/report"
        ).get_data(as_text=True)
        assert b"D\\351tails des scores indisponibles." in client.get(
            f"/runs/{run['id']}/report?format=pdf"
        ).data
        results["decisions"] = []
        results["below_threshold"] = []
        assert "| montant | 0 |" in client.get(f"/runs/{run['id']}/report").get_data(as_text=True)
        assert client.get(f"/runs/{run['id']}/report?format=pdf").data.startswith(b"%PDF-")
        settings["test_report"]["metrics"] = ["indicateur_inconnu"]
        html = client.get(f"/runs/{run['id']}").get_data(as_text=True)
        assert "n&#39;est pas prise en charge" in html
        assert "Décisions" in html
        assert client.get(f"/runs/{run['id']}/report").status_code == 422
        settings["test_report"]["enabled"] = False
        assert "Rapport de test" not in client.get(f"/runs/{run['id']}").get_data(as_text=True)
        assert client.get(f"/runs/{run['id']}/report").status_code == 404
        run["status"] = "pending"
        assert client.get(f"/runs/{run['id']}/report").status_code == 409


def test_rapport_pdf_pagine_toutes_les_decisions(
    report_data: tuple[dict[str, Any], dict[str, Any], dict[str, Any]], # pylint: disable=W0621
) -> None:
    """Un rapport volumineux conserve les premières et dernières décisions."""
    run, results, settings = deepcopy(report_data)
    sample = results["decisions"][0]
    results["decisions"] = [
        {**sample, "left": [index + 1], "score": str(-index)}
        for index in range(100)
    ]
    results["below_threshold"] = []
    result = build_report(run, results, settings)
    assert result is not None
    content = report_pdf(result)
    assert len(re.findall(rb"/Type\s*/Page\b", content)) > 1
    assert b"0.00 points" in content
    assert b"-99.00 points" in content
