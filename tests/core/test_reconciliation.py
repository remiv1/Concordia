"""Tests métier du rapprochement de jeux Silver."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

import pytest

from functions.reconciliation import CandidateLimitError, ReconciliationError, reconcile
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


def test_ne_cherche_que_les_formes_activees_par_le_modele() -> None:
    """Teste que seules les formes activées par le modèle sont recherchées."""
    raw = deepcopy(SCENARIOS["model"])
    raw["grouping"]["shapes"] = ["N-1"]
    case = SCENARIOS["cases"]["un_vers_plusieurs"]

    assert reconcile(ModelDocument.model_validate(raw), case["left"], case["right"]) == []


def test_budget_de_candidats_inclut_paires_et_groupes() -> None:
    """Teste que le budget de candidats inclut à la fois les paires et les groupes."""
    case = SCENARIOS["cases"]["un_vers_plusieurs"]
    model = ModelDocument.model_validate(SCENARIOS["model"])

    with pytest.raises(CandidateLimitError, match="2"):
        reconcile(model, case["left"], case["right"], max_candidates=2)
    assert len(reconcile(model, case["left"], case["right"], max_candidates=3)) == 1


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


def test_parametre_invalide_rejete_meme_sans_candidat() -> None:
    """Teste que les paramètres invalides sont rejetés même sans candidats."""
    raw = deepcopy(SCENARIOS["model"])
    raw["rules"][0]["parameters"] = {"inconnu": True}

    with pytest.raises(ReconciliationError, match="quantites_egales.*inconnu"):
        reconcile(ModelDocument.model_validate(raw), [], [])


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
