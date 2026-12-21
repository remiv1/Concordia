"""Rapprochement en mémoire de deux jeux Silver.

.. errorclass::
    - `ReconciliationError`: Le rapprochement ne peut pas être exécuté.
    - `CandidateLimitError`: La limite de candidats configurée est dépassée.

.. class::
    - `CandidateDecision`: Décision et explications relatives à un candidat.
    - `Reconciler`: Évalue les candidats selon un modèle de rapprochement.

.. functions::
    - `reconcile`: Rapproche deux jeux Silver selon un modèle.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal, InvalidOperation
from itertools import combinations
from math import comb
import re
from typing import Literal

from pydantic import ConfigDict

from functions.rules import (
    BoolealRules as Booleal,
    DatalRules as Datal,
    GeneralRules as General,
    MAPPER,
    NumericalRules as Numerical,
    StringalRules as Stringal,
)
from functions.transformation.general import CAST_TYPES
from functions.validate_model import ModelValidator
from models.contracts.model import (
    DecisionPolicy, ModelDocument, PolicyRule, Rule, Thresholds, Transformation,
)
from models.contracts.run import (
    DecisionOutcome, DecisionReason, DecisionStatus, JsonDataset, JsonScalar, RuleEvaluation,
    RuleResult, ScoreStep,
)
from personalized.registry import functions, invoke

type Value = JsonScalar | Decimal
type CandidateSize = tuple[int, int]

DEFAULT_MAX_CANDIDATES = 10_000


class ReconciliationError(ValueError):
    """Un rapprochement ne peut pas être exécuté."""


class CandidateLimitError(ReconciliationError):
    """La limite de paires et de groupes candidats est dépassée."""


class CandidateDecision(DecisionOutcome):
    """Décision et éléments d'explication complets d'un candidat évalué."""

    model_config = ConfigDict(frozen=True)

    thresholds: Thresholds
    rule_details: dict[str, RuleEvaluation]
    score_details: list[ScoreStep]


class Reconciler:
    """Évalue les candidats d'un modèle à partir de deux jeux Silver.

    .. methods::
        - `run`: Évalue les candidats et renvoie les décisions pertinentes.
        - `validate`: Vérifie les politiques et la limite avant évaluation.
    """

    def __init__(self, document: ModelDocument, left: JsonDataset, right: JsonDataset) -> None:
        """Prépare les index et les métadonnées des deux jeux.

        :param document: Modèle définissant les mappings, règles et politiques.
        :type document: ModelDocument
        :param left: Jeu de données du côté gauche.
        :type left: JsonDataset
        :param right: Jeu de données du côté droit.
        :type right: JsonDataset
        """
        self._document = document
        self._left = left
        self._right = right
        self._mappings = {item.id: item for item in document.mapping}
        self._rules = {item.id: item for item in document.rules}
        self._left_numeric = self._numeric_fields("left")
        self._right_numeric = self._numeric_fields("right")

    def run(
        self,
        *,
        max_candidates: int | None = DEFAULT_MAX_CANDIDATES,
    ) -> list[CandidateDecision]:
        """Évalue les paires et groupes autorisés, puis signale les conflits.

        :param max_candidates: Limite de candidats, ou None pour la désactiver.
        :type max_candidates: int | None
        :returns: Candidats confirmés ou ambigus, avec scores et règles évaluées.
        :rtype: list[CandidateDecision]
        :raises CandidateLimitError: Si la limite est dépassée.
        :raises ReconciliationError: Si la configuration ou une valeur est invalide.
        """
        self.validate(max_candidates=max_candidates)
        return self._run()[0]

    def run_with_diagnostics(
        self, *, max_candidates: int | None = DEFAULT_MAX_CANDIDATES
    ) -> tuple[list[CandidateDecision], list[CandidateDecision]]:
        """Rapproche les lignes et conserve les meilleurs candidats sous le seuil.

        :param max_candidates: Limite de candidats, ou None pour la désactiver.
        :type max_candidates: int | None

        :returns: Décisions et meilleurs candidats sous le seuil d'ambiguïté.
        :rtype: tuple[list[CandidateDecision], list[CandidateDecision]]

        :raises ReconciliationError: Si la limite ou la configuration est invalide.
        """
        self.validate(max_candidates=max_candidates)
        return self._run()

    def _run(self) -> tuple[list[CandidateDecision], list[CandidateDecision]]:
        """Sélectionne les décisions et les diagnostics sans modifier les jeux.
        
        :returns: Tuple contenant les décisions et les meilleurs candidats sous le seuil.
        :rtype: tuple[list[CandidateDecision], list[CandidateDecision]]
        """
        decisions: list[CandidateDecision] = []
        below_threshold: list[CandidateDecision] = []
        matched_left: set[int] = set()
        matched_right: set[int] = set()
        for left_line in range(1, len(self._left) + 1):
            best = self._best_candidates(left_line, matched_right)
            if best and best[0].status == "below_threshold":
                below_threshold.extend(best)
            elif len(best) > 1:
                decisions.extend(
                    candidate.model_copy(update={"status": "ambiguous", "reason": "equal_score"})
                    for candidate in best
                )
            elif best:
                candidate = best[0]
                decisions.append(candidate)
                if candidate.status == "match":
                    matched_left.add(left_line)
                    matched_right.add(candidate.right[0])

        left_rows = [line for line in range(1, len(self._left) + 1) if line not in matched_left]
        right_rows = [line for line in range(1, len(self._right) + 1) if line not in matched_right]
        decisions.extend(
            self._reject_overlaps(list(self._evaluate_candidates(left_rows, right_rows)))
        )
        return decisions, below_threshold

    def _best_candidates(
        self,
        left_line: int,
        matched_right: set[int],
    ) -> list[CandidateDecision]:
        """Recherche les meilleurs candidats disponibles pour une ligne gauche.
        
        :param left_line: Ligne gauche pour laquelle rechercher les candidats.
        :type left_line: int
        :param matched_right: Ensemble des lignes droites déjà appariées.
        :type matched_right: set[int]

        :returns: Liste des meilleurs candidats pour la ligne gauche.
        :rtype: list[CandidateDecision]
        """
        best: list[CandidateDecision] = []
        for right_line in range(1, len(self._right) + 1):
            if right_line in matched_right:
                continue
            candidate = self._evaluate(
                self._document.decision_policy, (left_line,), (right_line,)
            )
            if not best or candidate.score > best[0].score:
                best = [candidate]
            elif candidate.score == best[0].score:
                best.append(candidate)
        return best

    def validate(
        self,
        *,
        max_candidates: int | None = DEFAULT_MAX_CANDIDATES,
    ) -> None:
        """Vérifie le budget et les politiques sans évaluer les candidats.

        :param max_candidates: Nombre maximal de candidats, ou None sans limite.
        :type max_candidates: int | None
        :raises ReconciliationError: Si la limite ou une politique est invalide.
        """
        if max_candidates is not None:
            self._check_budget(max_candidates)
        self._validate_policy(self._document.decision_policy)
        if self._document.grouping is not None:
            self._validate_policy(self._document.grouping.decision_policy)

    def _sizes(self) -> Iterator[CandidateSize]:
        """Produit les tailles de groupes autorisées par la configuration.

        :returns: Couples de tailles gauche/droite à comparer.
        :rtype: Iterator[CandidateSize]
        """
        left, right = len(self._left), len(self._right)
        if not left or not right:
            return
        yield 1, 1
        grouping = self._document.grouping
        if grouping is None:
            return
        left_sizes = range(2, min(left, grouping.max_left_size) + 1)
        right_sizes = range(2, min(right, grouping.max_right_size) + 1)
        for shape in grouping.shapes:
            match shape:
                case "1-N":
                    yield from ((1, size) for size in right_sizes)
                case "N-1":
                    yield from ((size, 1) for size in left_sizes)
                case "N-M":
                    if right_sizes:
                        yield from (
                            (left_size, right_size)
                            for left_size in left_sizes for right_size in right_sizes
                        )

    def _check_budget(self, limit: int) -> None:
        """Vérifie que le nombre théorique de candidats respecte la limite.

        :param limit: Nombre maximal de candidats évaluables.
        :type limit: int
        :raises ReconciliationError: Si la limite n'est pas positive.
        :raises CandidateLimitError: Si le nombre théorique dépasse la limite.
        """
        if limit < 1:
            raise ReconciliationError("La limite de candidats doit être positive.")
        left, right = len(self._left), len(self._right)
        total = 0
        for left_size, right_size in self._sizes():
            total += comb(left, left_size) * comb(right, right_size)
            if total > limit:
                raise CandidateLimitError(f"Limite de {limit} candidats dépassée.")

    def _evaluate_candidates(
        self,
        left_rows: list[int],
        right_rows: list[int],
    ) -> Iterator[CandidateDecision]:
        """Évalue les groupes autorisés sur les lignes non confirmées.

        :param left_rows: Indices des lignes non confirmées du côté gauche.
        :type left_rows: list[int]
        :param right_rows: Indices des lignes non confirmées du côté droit.
        :type right_rows: list[int]

        :returns: Itérateur sur les décisions candidates évaluées.
        :rtype: Iterator[CandidateDecision]
        """
        grouping = self._document.grouping
        if grouping is None:
            return
        for left_size, right_size in self._sizes():
            if left_size == 1 and right_size == 1:
                continue
            for left_lines in combinations(left_rows, left_size):
                for right_lines in combinations(right_rows, right_size):
                    result = self._evaluate(grouping.decision_policy, left_lines, right_lines)
                    if result.status != "below_threshold":
                        yield result

    @staticmethod
    def _reject_overlaps(decisions: list[CandidateDecision]) -> list[CandidateDecision]:
        """Marque comme ambigus les résultats qui partagent des lignes.

        :param decisions: Décisions candidates à vérifier.
        :type decisions: list[CandidateDecision]
        :returns: Décisions avec les chevauchements reclassés.
        :rtype: list[CandidateDecision]
        """
        left: Counter[int] = Counter()
        right: Counter[int] = Counter()
        for item in decisions:
            if item.status == "match":
                left.update(item.left)
                right.update(item.right)
        return [
            item.model_copy(update={"status": "ambiguous", "reason": "overlap"})
            if item.status == "match" and (
                any(left[line] > 1 for line in item.left)
                or any(right[line] > 1 for line in item.right)
            )
            else item
            for item in decisions
        ]

    def _validate_policy(self, policy: DecisionPolicy) -> None:
        """Valide les seuils, pondérations et règles d'une politique.

        :param policy: Politique de décision à vérifier.
        :type policy: DecisionPolicy
        :raises ReconciliationError: Si la politique ou l'une de ses règles est invalide.
        """
        if policy.thresholds is None or not policy.rules:
            raise ReconciliationError(
                "La politique de rapprochement exige des règles et des seuils."
            )
        self._decimal(policy.thresholds.match)
        self._decimal(policy.thresholds.ambiguous)
        checked: set[str] = set()
        for step in policy.rules:
            self._decimal(step.weight)
            for name in self._rule_names(step):
                if name in checked:
                    continue
                diagnostics = ModelValidator.validate_rule(self._rules[name], ("rules", name))
                if diagnostics:
                    raise ReconciliationError(f"Règle {name} : {diagnostics[0]['msg']}")
                checked.add(name)

    def _evaluate(
        self,
        policy: DecisionPolicy,
        left: tuple[int, ...],
        right: tuple[int, ...]
    ) -> CandidateDecision:
        """Évalue une combinaison de lignes avec la politique indiquée.

        :param policy: Politique de décision applicable au candidat.
        :type policy: DecisionPolicy
        :param left: Numéros des lignes du jeu gauche, à partir de 1.
        :type left: tuple[int, ...]
        :param right: Numéros des lignes du jeu droit, à partir de 1.
        :type right: tuple[int, ...]

        :returns: Décision et détails de l'évaluation.
        :rtype: CandidateDecision

        :raises ReconciliationError: Si les seuils ou les valeurs évaluées sont invalides.
        """
        thresholds = policy.thresholds
        if thresholds is None:
            raise ReconciliationError("Seuils de décision absents.")
        score, results, missing_fields, rule_details, score_details = self._score(
            policy, left, right
        )
        status: DecisionStatus
        reason: DecisionReason
        if score >= self._decimal(thresholds.match):
            status, reason = "match", "threshold_reached"
        elif score >= self._decimal(thresholds.ambiguous):
            status, reason = "ambiguous", "below_match_threshold"
        else:
            status, reason = "below_threshold", "below_ambiguous_threshold"
        return CandidateDecision.model_construct(
            left=left, right=right, score=score, status=status, reason=reason,
            rule_results=results, missing_fields=missing_fields, thresholds=thresholds,
            rule_details=rule_details, score_details=score_details,
        )

    def _score(
        self, policy: DecisionPolicy, left: tuple[int, ...], right: tuple[int, ...]
    ) -> tuple[
        Decimal, dict[str, RuleResult], dict[str, tuple[str, ...]],
        dict[str, RuleEvaluation], list[ScoreStep],
    ]:
        """Calcule le score et conserve les détails des règles et des étapes.

        :param policy: Politique de décision contenant les règles et leur logique.
        :type policy: DecisionPolicy
        :param left: Numéros des lignes du jeu gauche, à partir de 1.
        :type left: tuple[int, ...]
        :param right: Numéros des lignes du jeu droit, à partir de 1.
        :type right: tuple[int, ...]

        :returns: Score total, résultats des règles, champs manquants, détails des règles et étapes.
        :rtype: tuple[
            Decimal, dict[str, RuleResult], dict[str, tuple[str, ...]],
            dict[str, RuleEvaluation], list[ScoreStep],
        ]
        """
        score = Decimal(0)
        missing_fields: dict[str, tuple[str, ...]] = {}
        rule_details: dict[str, RuleEvaluation] = {}
        score_details: list[ScoreStep] = []
        stopped = False
        for step in policy.rules:
            if stopped:
                score_details.append(ScoreStep(
                    rules=self._rule_names(step), logic=step.logic,
                    weight=self._decimal(step.weight), contribution=Decimal(0),
                    evaluated=False, condition_met=None, stop=step.stop,
                ))
                continue
            result = self._score_step(step, left, right, rule_details, missing_fields)
            score += result.contribution
            score_details.append(result)
            if result.condition_met and step.stop:
                stopped = True
        results: dict[str, RuleResult] = {
            name: detail.result for name, detail in rule_details.items()
        }
        return score, results, missing_fields, rule_details, score_details

    def _score_step(
        self,
        step: PolicyRule,
        left: tuple[int, ...],
        right: tuple[int, ...],
        rule_details: dict[str, RuleEvaluation],
        missing_fields: dict[str, tuple[str, ...]],
    ) -> ScoreStep:
        """Évalue une étape en réutilisant les résultats des règles déjà calculées.

        :param step: Étape de politique à évaluer.
        :type step: PolicyRule
        :param left: Numéros des lignes du jeu gauche, à partir de 1.
        :type left: tuple[int, ...]
        :param right: Numéros des lignes du jeu droit, à partir de 1.
        :type right: tuple[int, ...]
        :param rule_details: Détails des règles déjà évaluées.
        :type rule_details: dict[str, RuleEvaluation]
        :param missing_fields: Champs manquants déjà identifiés.
        :type missing_fields: dict[str, tuple[str, ...]]

        :returns: Détails de l'étape évaluée.
        :rtype: ScoreStep
        """
        names = self._rule_names(step)
        weight = self._decimal(step.weight)
        for name in names:
            if name not in rule_details:
                detail, missing = self._rule(name, left, right)
                rule_details[name] = detail
                if missing:
                    missing_fields[name] = missing
        results: dict[str, RuleResult] = {name: rule_details[name].result for name in names}
        condition_met = self._condition_met(step.logic, names, results)
        contribution = weight if condition_met else Decimal(0)
        if step.rule is not None and not condition_met:
            detail = rule_details[step.rule]
            if detail.operation == "string_similarity" and detail.similarity is not None:
                contribution = weight * self._decimal(detail.similarity)
        return ScoreStep(
            rules=names, logic=step.logic, weight=weight, contribution=contribution,
            evaluated=True, condition_met=condition_met, stop=step.stop,
        )

    @staticmethod
    def _rule_names(step: PolicyRule) -> list[str]:
        """Renvoie les identifiants de règle référencés par une étape.

        :param step: Étape de politique à examiner.
        :type step: PolicyRule

        :returns: Identifiants de règle associés à l'étape.
        :rtype: list[str]
        """
        return [step.rule] if step.rule is not None else step.rules or []

    @staticmethod
    def _condition_met(
        logic: Literal["and", "or", "xor"] | None, names: list[str], results: dict[str, RuleResult]
    ) -> bool:
        """Évalue la condition logique d'une étape de politique.

        :param logic: Opérateur logique configuré, ou ``None`` pour OU.
        :type logic: Literal["and", "or", "xor"] | None
        :param names: Règles à agréger.
        :type names: list[str]
        :param results: Résultats déjà calculés pour les règles.
        :type results: dict[str, RuleResult]

        :returns: ``True`` si la condition est satisfaite.
        :rtype: bool
        """
        passed = sum(results[name] == "passed" for name in names)
        match logic:
            case "xor":
                return passed == 1
            case "and":
                return passed == len(names)
            case _:
                return passed > 0

    def _rule(
        self, name: str, left: tuple[int, ...], right: tuple[int, ...]
    ) -> tuple[RuleEvaluation, tuple[str, ...]]:
        """Évalue une règle et conserve ses valeurs ainsi que les champs manquants.
        
        :param name: Nom de la règle à évaluer.
        :type name: str
        :param left: Indices des champs du côté gauche.
        :type left: tuple[int, ...]
        :param right: Indices des champs du côté droit.
        :type right: tuple[int, ...]

        :returns: Résultat de l'évaluation de la règle et champs manquants.
        :rtype: tuple[RuleEvaluation, tuple[str, ...]]
        """
        rule = self._rules[name]
        mapping = self._mappings[rule.mapping]
        try:
            lval = self._field_value(
                self._left, left, mapping.left, mapping.left in self._left_numeric
            )
            rval = self._field_value(
                self._right, right, mapping.right, mapping.right in self._right_numeric
            )
            missing = tuple(
                field_name for value, field_name in (
                    (lval, f"left.{mapping.left}"), (rval, f"right.{mapping.right}")
                ) if value is None
            )
            similarity: float | None = None
            result: RuleResult = "not_evaluable"
            if not missing:
                passed, similarity = self._apply_rule(rule, lval, rval)
                result = "passed" if passed else "failed"
            return RuleEvaluation(
                result=result, operation=rule.operation, mapping=rule.mapping,
                left_field=mapping.left, right_field=mapping.right, left_value=lval,
                right_value=rval, parameters=rule.parameters, similarity=similarity,
                measurements=self._measurements(rule, lval, rval) if not missing else {},
            ), missing
        except (ValueError, TypeError, ArithmeticError, re.error) as error:
            raise ReconciliationError(
                f"Règle {name}, lignes gauche {left}, droite {right} : {error}"
            ) from error

    def _measurements(self, rule: Rule, left: Value, right: Value) -> dict[str, Decimal | float]:
        """Conserve les écarts utilisés par les règles de tolérance.

        :param rule: Règle appliquée.
        :type rule: Rule
        :param left: Valeur du côté gauche.
        :type left: Value
        :param right: Valeur du côté droit.
        :type right: Value

        :returns: Dictionnaire des mesures calculées.
        :rtype: dict[str, Decimal | float]
        """
        if rule.operation == "numeric_tolerance":
            right_number = self._decimal(right)
            difference = abs(self._decimal(left) - right_number)
            measurements: dict[str, Decimal | float] = {"absolute_difference": difference}
            tolerance_type = rule.parameters.get("type", rule.parameters.get("type_"))
            if tolerance_type == "RELATIVE" and right_number != 0:
                measurements["relative_difference"] = float(difference) / float(abs(right_number))
            return measurements
        if rule.operation == "date_tolerance" and isinstance(left, str) and isinstance(right, str):
            difference = datetime.fromisoformat(left) - datetime.fromisoformat(right)
            return {"absolute_difference_seconds": abs(difference.total_seconds())}
        return {}

    def _apply_rule(self, rule: Rule, left: Value, right: Value) -> tuple[bool, float | None]:
        """Applique une règle et retourne son résultat et sa similarité éventuelle.
        
        :param rule: Règle à appliquer.
        :type rule: Rule
        :param left: Valeur du côté gauche.
        :type left: Value
        :param right: Valeur du côté droit.
        :type right: Value

        :returns: Tuple contenant le résultat de la règle et la similarité éventuelle.
        :rtype: tuple[bool, float | None]
        """
        parameters = dict(rule.parameters)
        if rule.personalized:
            function = functions("RULES").get(rule.operation)
            if function is None:
                raise ReconciliationError("Règle personnalisée inconnue.")
            return self._boolean_result(invoke(function, left, right, **parameters)), None
        if rule.operation == "numeric_tolerance":
            self._normalize_tolerance(parameters)
        instance = self._rule_instance(rule.operation, left, right)
        if rule.operation == "string_similarity" and isinstance(instance, Stringal):
            return instance.evaluate_similarity(**parameters)
        method = getattr(instance, MAPPER[rule.operation].__name__)
        return self._boolean_result(method(**parameters)), None

    @staticmethod
    def _boolean_result(result: object) -> bool:
        if not isinstance(result, bool):
            raise ReconciliationError("La règle doit retourner un booléen.")
        return result

    def _normalize_tolerance(self, parameters: dict[str, Value]) -> None:
        if "type" in parameters:
            if "type_" in parameters:
                raise ReconciliationError("Utiliser type ou type_, mais pas les deux.")
            parameters["type_"] = parameters.pop("type")
        if "value" in parameters:
            tolerance = self._decimal(parameters["value"])
            parameters["value"] = (
                float(tolerance) if parameters.get("type_") == "RELATIVE" else tolerance
            )

    def _rule_instance(
        self, operation: str, left: Value, right: Value
    ) -> Booleal | Datal | General | Numerical | Stringal:
        """Construit l'instance de règle correspondant à l'opération et aux types.

        :param operation: Nom de l'opération configurée.
        :type operation: str
        :param left: Valeur du côté gauche.
        :type left: Value
        :param right: Valeur du côté droit.
        :type right: Value

        :returns: Instance de la classe qui implémente l'opération.
        :rtype: Booleal | Datal | General | Numerical | Stringal

        :raises ReconciliationError: Si les types ne conviennent pas à l'opération.
        """
        match operation:
            case _ if operation.startswith("numeric_"):
                return Numerical(self._decimal(left), self._decimal(right))
            case "and" | "or" | "xor":
                if isinstance(left, bool) and isinstance(right, bool):
                    return Booleal(left, right)
            case _ if operation.startswith("date_"):
                if isinstance(left, str) and isinstance(right, str):
                    return Datal(left, right)
            case "starts_with" | "ends_with" | "string_similarity" | "regex_match":
                if isinstance(left, str) and isinstance(right, str):
                    return Stringal(left, right)
            case _:
                return self._general_rule_instance(left, right)
        raise ReconciliationError("Types incompatibles avec la règle.")

    def _general_rule_instance(self, left: Value, right: Value) -> General:
        """Construit une règle générale après vérification des types des valeurs.

        :param left: Valeur du côté gauche.
        :type left: Value
        :param right: Valeur du côté droit.
        :type right: Value

        :returns: Instance de la classe de règles générales.
        :rtype: General

        :raises ReconciliationError: Si les types des valeurs ne sont pas compatibles.
        """
        if isinstance(left, str) and isinstance(right, str):
            return General(left=left, right=right)
        if isinstance(left, bool) and isinstance(right, bool):
            return General(left=left, right=right)
        if type(left) in (int, float, Decimal) or type(right) in (int, float, Decimal):
            if not isinstance(left, bool) and not isinstance(right, bool):
                return General(left=self._decimal(left), right=self._decimal(right))
        raise ReconciliationError("Types incompatibles avec la règle.")

    def _field_value(
        self, rows: JsonDataset, lines: tuple[int, ...], name: str, numeric: bool
    ) -> Value:
        """Extrait et normalise un champ pour une ou plusieurs lignes.

        :param rows: Jeu de données source.
        :type rows: JsonDataset
        :param lines: Numéros des lignes à agréger, à partir de 1.
        :type lines: tuple[int, ...]
        :param name: Nom du champ à lire.
        :type name: str
        :param numeric: Indique si la valeur doit être convertie en nombre.
        :type numeric: bool

        :returns: Valeur du champ, ou ``None`` si une valeur est absente.
        :rtype: Value
        """
        values = [rows[line - 1].get(name) for line in lines]
        if any(value is None or value == "" for value in values):
            return None
        if len(lines) > 1:
            return sum((self._decimal(value) for value in values), Decimal(0))
        value = values[0]
        return self._decimal(value) if numeric else value

    @staticmethod
    def _decimal(value: Value) -> Decimal:
        """Convertit une valeur en décimal fini.

        :param value: Valeur à convertir.
        :type value: Value

        :returns: Valeur numérique normalisée.
        :rtype: Decimal

        :raises ReconciliationError: Si la valeur n'est pas un nombre fini.
        """
        if value is None or isinstance(value, bool):
            raise ReconciliationError("Valeur numérique attendue.")
        try:
            result = Decimal(str(value))
        except InvalidOperation as error:
            raise ReconciliationError("Valeur numérique attendue.") from error
        if not result.is_finite():
            raise ReconciliationError("Valeur numérique finie attendue.")
        return result

    def _numeric_fields(self, side: Literal["left", "right"]) -> set[str]:
        """Détermine les champs numériques après application des transformations.

        :param side: Côté source à inspecter.
        :type side: Literal["left", "right"]

        :returns: Noms des champs dont les valeurs sont numériques.
        :rtype: set[str]
        """
        sources = self._document.sources
        source = sources.left if side == "left" else sources.right
        fields = {item.name for item in source.fields if item.type in ("integer", "float")}
        for item in self._document.transformations:
            name = item.output or item.input
            if item.source != side or name is None:
                continue
            match self._last_cast_is_numeric(item):
                case True:
                    fields.add(name)
                case False:
                    fields.discard(name)
                case None:
                    continue
        return fields

    @staticmethod
    def _last_cast_is_numeric(transformation: Transformation) -> bool | None:
        """Détermine le type numérique de la dernière conversion d'une pipeline.

        :param transformation: Transformation à examiner.
        :type transformation: Transformation

        :returns: ``True`` ou ``False`` si un cast est trouvé, sinon ``None``.
        :rtype: bool | None
        """
        for operation in reversed(transformation.pipeline):
            if operation.operation != "cast":
                continue
            target = operation.parameters.get("target_type")
            if isinstance(target, str) and target in CAST_TYPES:
                return CAST_TYPES[target] in (int, float, Decimal)
        return None


def reconcile(
    document: ModelDocument,
    left: JsonDataset,
    right: JsonDataset,
    *,
    max_candidates: int | None = DEFAULT_MAX_CANDIDATES,
) -> list[CandidateDecision]:
    """Rapproche deux jeux Silver selon le modèle et la limite indiqués.
    
    :param document: Modèle de rapprochement à utiliser.
    :type document: ModelDocument
    :param left: Jeu de données côté gauche.
    :type left: JsonDataset
    :param right: Jeu de données côté droit.
    :type right: JsonDataset
    :param max_candidates: Nombre maximum de candidats à retourner.
    :type max_candidates: int | None

    :returns: Liste des décisions de rapprochement.
    :rtype: list[CandidateDecision]
    """
    return Reconciler(document, left, right).run(max_candidates=max_candidates)
