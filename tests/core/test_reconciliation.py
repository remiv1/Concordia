"""Tests métier du rapprochement de jeux Silver."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

import pytest

from functions.reconciliation import CandidateLimitError, Reconciler, ReconciliationError, reconcile
from functions.validate_model import ModelValidator
from models.contracts.model import ModelDocument


SCENARIOS = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "reconciliation" / "cases.json")
    .read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", SCENARIOS["cases"].values(), ids=SCENARIOS["cases"])
def test_rapprochement_des_colis_et_lots(case: dict[str, Any]) -> None:
    """Teste le rapprochement des colis et des lots."""
    raw = deepcopy(SCENARIOS["model"])
    if "group_match_threshold" in case:
        raw["grouping"]["decision_policy"]["thresholds"]["match"] = case["group_match_threshold"]
    if "pair_policy_rules" in case:
        raw["decision_policy"]["rules"] = case["pair_policy_rules"]
    assert not ModelValidator().validate(raw)

    decisions = reconcile(ModelDocument.model_validate(raw), case["left"], case["right"])

    actual = [
        [list(item.left), list(item.right), item.score, item.status, item.reason]
        for item in decisions
    ]
    assert actual == case["expected"]
    if "rule_results" in case:
        assert decisions[0].rule_results == case["rule_results"]
        assert decisions[0].missing_fields == {"references_egales": ("left.reference",)}
        assert [step.evaluated for step in decisions[0].score_details] == [True, False]


def test_ne_cherche_que_les_formes_activees_par_le_modele() -> None:
    """Teste que seules les formes activées par le modèle sont recherchées."""
    raw = deepcopy(SCENARIOS["model"])
    raw["grouping"]["shapes"] = ["N-1"]
    case = SCENARIOS["cases"]["un_vers_plusieurs"]

    assert not reconcile(ModelDocument.model_validate(raw), case["left"], case["right"])


def test_budget_de_candidats_inclut_paires_et_groupes() -> None:
    """Teste que le budget de candidats inclut à la fois les paires et les groupes."""
    case = SCENARIOS["cases"]["un_vers_plusieurs"]
    model = ModelDocument.model_validate(SCENARIOS["model"])

    with pytest.raises(CandidateLimitError, match="2"):
        reconcile(model, case["left"], case["right"], max_candidates=2)
    assert len(reconcile(model, case["left"], case["right"], max_candidates=3)) == 1
    assert len(reconcile(model, case["left"], case["right"], max_candidates=None)) == 1


@pytest.mark.parametrize(("weight", "expected"), [(64, []), (65, ["ambiguous"])])
def test_seuil_ambigu_inclusif_sans_configuration_de_groupe(
    weight: int, expected: list[str]
) -> None:
    """Teste que le seuil ambigu est inclusif sans configuration de groupe."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    raw["decision_policy"]["rules"][0]["weight"] = weight
    case = SCENARIOS["cases"]["paire"]

    decisions = reconcile(ModelDocument.model_validate(raw), case["left"], case["right"])

    assert [item.status for item in decisions] == expected


def test_validation_rejette_une_regle_de_groupe_sans_agregation() -> None:
    """Teste que la validation rejette une règle de groupe sans agrégation."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]["right"]["quantite"]

    errors = ModelValidator().validate(raw)
    assert any(item["loc"][:3] == ["body", "grouping", "right"] for item in errors)
    with pytest.raises(ValueError, match="quantite"):
        ModelDocument.model_validate(raw)


@pytest.mark.parametrize("max_candidates", [10_000, None])
def test_parametre_invalide_rejete_meme_sans_candidat(max_candidates: int | None) -> None:
    """Teste que les paramètres invalides sont rejetés même sans candidats."""
    raw = deepcopy(SCENARIOS["model"])
    raw["rules"][0]["parameters"] = {"inconnu": True}

    with pytest.raises(ReconciliationError, match="quantites_egales.*inconnu"):
        reconcile(ModelDocument.model_validate(raw), [], [], max_candidates=max_candidates)


def test_tolerance_relative_inclut_la_borne() -> None:
    """Teste que la tolérance relative inclut la borne."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    raw["rules"][0]["operation"] = "numeric_tolerance"
    raw["rules"][0]["parameters"] = {"type": "RELATIVE", "value": 0.1}

    decisions = reconcile(
        ModelDocument.model_validate(raw),
        [{"unites": 110}, {"unites": 111}],
        [{"quantite": 100}],
    )

    assert [(item.left, item.status) for item in decisions] == [((1,), "match")]
    assert decisions[0].rule_details["quantites_egales"].measurements == {
        "absolute_difference": 10, "relative_difference": 0.1
    }


def test_choisit_le_meilleur_candidat_disponible_dans_l_ordre_gauche() -> None:
    """Chaque gauche choisit son meilleur droit, qui ne peut plus être réutilisé."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    raw["decision_policy"]["rules"] = [
        {"rule": "quantites_egales", "weight": 65},
        {"rule": "references_egales", "weight": 20},
    ]
    decisions = reconcile(
        ModelDocument.model_validate(raw),
        [{"unites": 1, "reference": "A"}, {"unites": 1, "reference": "B"}],
        [{"quantite": 1, "numero": "B"}, {"quantite": 1, "numero": "A"}],
    )
    assert [(d.left, d.right, d.score, d.status) for d in decisions] == [
        ((1,), (2,), 85, "match"), ((2,), (1,), 85, "match")
    ]


def test_egalites_et_propositions_ambigues_ne_reservent_pas_le_droit() -> None:
    """Les meilleurs ex æquo restent visibles et les droits restent disponibles."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    model = ModelDocument.model_validate(raw)
    decisions = reconcile(
        model, [{"unites": 1}, {"unites": 1}], [{"quantite": 1}, {"quantite": 1}]
    )
    assert [(d.left, d.right, d.status, d.reason) for d in decisions] == [
        ((1,), (1,), "ambiguous", "equal_score"),
        ((1,), (2,), "ambiguous", "equal_score"),
        ((2,), (1,), "ambiguous", "equal_score"),
        ((2,), (2,), "ambiguous", "equal_score"),
    ]

    raw["decision_policy"]["rules"][0]["weight"] = 65
    decisions = reconcile(
        ModelDocument.model_validate(raw), [{"unites": 1}, {"unites": 1}], [{"quantite": 1}]
    )
    assert [(d.left, d.right, d.status) for d in decisions] == [
        ((1,), (1,), "ambiguous"), ((2,), (1,), "ambiguous")
    ]


def test_diagnostics_conservent_les_meilleurs_candidats_sous_le_seuil() -> None:
    """Les meilleurs candidats écartés restent visibles sans réserver leur droit."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    raw["decision_policy"]["rules"][0]["weight"] = 20
    engine = Reconciler(
        ModelDocument.model_validate(raw),
        [{"unites": 1}, {"unites": 1}],
        [{"quantite": 2}, {"quantite": 1}, {"quantite": 1}],
    )

    decisions, diagnostics = engine.run_with_diagnostics()

    assert not decisions
    assert [(d.left, d.right, d.score, d.status, d.reason) for d in diagnostics] == [
        ((1,), (2,), 20, "below_threshold", "below_ambiguous_threshold"),
        ((1,), (3,), 20, "below_threshold", "below_ambiguous_threshold"),
        ((2,), (2,), 20, "below_threshold", "below_ambiguous_threshold"),
        ((2,), (3,), 20, "below_threshold", "below_ambiguous_threshold"),
    ]


def test_groupes_utilisent_seulement_les_lignes_non_confirmees() -> None:
    """Les groupes sont recherchés après réservation des matchs 1-à-1."""
    decisions = reconcile(
        ModelDocument.model_validate(SCENARIOS["model"]),
        [{"unites": 100}, {"unites": 100}],
        [{"quantite": 100}, {"quantite": 40}, {"quantite": 60}],
    )
    assert [(d.left, d.right, d.status) for d in decisions] == [
        ((1,), (1,), "match"), ((2,), (2, 3), "match")
    ]


@pytest.mark.parametrize(("left", "right", "score", "status", "similarity"), [
    ("abcdefghij", "abcdefghiX", 20, "passed", 0.9),
    ("abcdefghij", "abcdefghXX", 16, "failed", 0.8),
    ("abcdefghijklmnopqrst", "abcdefghijklmnopqXYZ", 20, "passed", 0.85),
])
def test_similarite_individuelle_enregistre_mesure_et_contribution(
    left: str, right: str, score: int, status: str, similarity: float
) -> None:
    """Sous le seuil, la contribution devient proportionnelle à la similarité."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    raw["rules"][2]["operation"] = "string_similarity"
    raw["rules"][2]["parameters"] = {"threshold": 0.85}
    raw["decision_policy"] = {
        "rules": [{"rule": "references_egales", "weight": 20}],
        "thresholds": {"match": 20, "ambiguous": 0},
    }
    decisions = reconcile(
        ModelDocument.model_validate(raw), [{"reference": left}], [{"numero": right}]
    )
    decision = decisions[0]
    assert decision.score == score
    assert decision.rule_results["references_egales"] == status
    details = decision.rule_details["references_egales"]
    assert details.similarity == pytest.approx(similarity)
    assert details.parameters["threshold"] == 0.85
    assert details.left_value == left
    assert details.right_value == right
    assert decision.score_details[0].contribution == score


@pytest.mark.parametrize(("algorithm", "left", "right", "similarity", "score"), [
    ("jaro_winkler", "MARTHA", "MARHTA", 0.9611111111111111, 96.11111111111111),
    ("token_set_ratio", "ab", "ac", 0.5, 50),
])
def test_nouveaux_algorithmes_similarite_dans_le_rapprochement(
    algorithm: str, left: str, right: str, similarity: float, score: float
) -> None:
    """La similarité calculée contribue au score même sous le seuil."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    raw["rules"][2]["operation"] = "string_similarity"
    raw["rules"][2]["parameters"] = {"threshold": 1.0, "algorithm": algorithm}
    raw["decision_policy"] = {
        "rules": [{"rule": "references_egales", "weight": 100}],
        "thresholds": {"match": 100, "ambiguous": 0},
    }
    decision = reconcile(
        ModelDocument.model_validate(raw), [{"reference": left}], [{"numero": right}]
    )[0]
    assert decision.rule_results["references_egales"] == "failed"
    assert decision.rule_details["references_egales"].similarity == pytest.approx(similarity)
    assert float(decision.score) == pytest.approx(score)


@pytest.mark.parametrize(("right", "score"), [("abcdefghiX", 100), ("abcdefghXX", 0)])
def test_similarite_dans_une_combinaison_conserve_la_ponderation_booleenne(
    right: str, score: int
) -> None:
    """Une étape combinée garde son poids entier uniquement si sa condition réussit."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    raw["rules"][2]["operation"] = "string_similarity"
    raw["rules"][2]["parameters"] = {"threshold": 0.85}
    raw["decision_policy"] = {
        "rules": [{
            "rules": ["quantites_egales", "references_egales"],
            "logic": "and", "weight": 100,
        }],
        "thresholds": {"match": 100, "ambiguous": 0},
    }
    decisions = reconcile(
        ModelDocument.model_validate(raw),
        [{"unites": 1, "reference": "abcdefghij"}],
        [{"quantite": 1, "numero": right}],
    )
    assert decisions[0].score == score


def test_similarite_partielle_ne_declenche_pas_stop() -> None:
    """Un seuil non atteint attribue sa contribution sans interrompre la politique."""
    raw = deepcopy(SCENARIOS["model"])
    del raw["grouping"]
    raw["rules"][2]["operation"] = "string_similarity"
    raw["rules"][2]["parameters"] = {"threshold": 0.85}
    raw["decision_policy"] = {
        "rules": [
            {"rule": "references_egales", "weight": 20, "stop": True},
            {"rule": "quantites_egales", "weight": 65},
        ],
        "thresholds": {"match": 85, "ambiguous": 65},
    }
    decisions = reconcile(
        ModelDocument.model_validate(raw),
        [{"unites": 1, "reference": "abcdefghij"}],
        [{"quantite": 1, "numero": "abcdefghXX"}],
    )
    assert decisions[0].score == 81
    assert decisions[0].status == "ambiguous"
    assert [step.evaluated for step in decisions[0].score_details] == [True, True]
