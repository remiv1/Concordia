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
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from itertools import combinations
from math import comb
import re
from typing import Literal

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
from models.contracts.model import DecisionPolicy, ModelDocument, PolicyRule, Rule, Transformation
from models.contracts.run import JsonDataset, JsonScalar

type RuleResult = Literal["passed", "failed", "not_evaluable"]
type Value = JsonScalar | Decimal
type CandidateSize = tuple[int, int]


class ReconciliationError(ValueError):
    """Un rapprochement ne peut pas être exécuté."""


class CandidateLimitError(ReconciliationError):
    """La limite de paires et de groupes candidats est dépassée."""


@dataclass(frozen=True, slots=True)
class CandidateDecision:
    """Décision et éléments d'explication, avec des numéros de ligne à partir de 1."""

    left: tuple[int, ...]
    right: tuple[int, ...]
    score: Decimal
    status: Literal["match", "ambiguous"]
    reason: Literal["threshold_reached", "below_match_threshold", "overlap"]
    rule_results: dict[str, RuleResult]
    missing_fields: dict[str, tuple[str, ...]]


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

    def run(self, *, max_candidates: int = 10_000) -> list[CandidateDecision]:
        """Évalue les paires et groupes autorisés, puis signale les conflits.

        :param max_candidates: Limite du nombre total de candidats avant évaluation.
        :type max_candidates: int
        :returns: Candidats confirmés ou ambigus, avec scores et règles évaluées.
        :rtype: list[CandidateDecision]
        :raises CandidateLimitError: Si la limite est dépassée.
        :raises ReconciliationError: Si la configuration ou une valeur est invalide.
        """
        self.validate(max_candidates=max_candidates)
        return self._reject_overlaps(list(self._evaluate_candidates()))

    def validate(self, *, max_candidates: int = 10_000) -> None:
        """Vérifie le budget et les politiques sans évaluer les candidats.

        :param max_candidates: Nombre maximal de candidats autorisés.
        :type max_candidates: int
        :raises ReconciliationError: Si la limite ou une politique est invalide.
        """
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

    def _evaluate_candidates(self) -> Iterator[CandidateDecision]:
        """Évalue les candidats de chaque taille autorisée.

        :returns: Décisions dont le score atteint le seuil d'ambiguïté.
        :rtype: Iterator[CandidateDecision]
        """
        left_rows = range(1, len(self._left) + 1)
        right_rows = range(1, len(self._right) + 1)
        grouping = self._document.grouping
        for left_size, right_size in self._sizes():
            policy = (
                grouping.decision_policy
                if grouping is not None and (left_size > 1 or right_size > 1)
                else self._document.decision_policy
            )
            for left_lines in combinations(left_rows, left_size):
                for right_lines in combinations(right_rows, right_size):
                    result = self._evaluate(policy, left_lines, right_lines)
                    if result is not None:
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
            replace(item, status="ambiguous", reason="overlap")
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
        self, policy: DecisionPolicy, left: tuple[int, ...], right: tuple[int, ...]
    ) -> CandidateDecision | None:
        """Évalue une combinaison de lignes avec la politique indiquée.

        :param policy: Politique de décision applicable au candidat.
        :type policy: DecisionPolicy
        :param left: Numéros des lignes du jeu gauche, à partir de 1.
        :type left: tuple[int, ...]
        :param right: Numéros des lignes du jeu droit, à partir de 1.
        :type right: tuple[int, ...]

        :returns: Décision si le score atteint un seuil, sinon ``None``.
        :rtype: CandidateDecision | None

        :raises ReconciliationError: Si les seuils ou les valeurs évaluées sont invalides.
        """
        thresholds = policy.thresholds
        if thresholds is None:
            raise ReconciliationError("Seuils de décision absents.")
        score, results, missing_fields = self._score(policy, left, right)
        if score >= self._decimal(thresholds.match):
            return CandidateDecision(
                left, right, score, "match", "threshold_reached", results, missing_fields
            )
        if score >= self._decimal(thresholds.ambiguous):
            return CandidateDecision(
                left, right, score, "ambiguous", "below_match_threshold", results, missing_fields
            )
        return None

    def _score(
        self, policy: DecisionPolicy, left: tuple[int, ...], right: tuple[int, ...]
    ) -> tuple[Decimal, dict[str, RuleResult], dict[str, tuple[str, ...]]]:
        """Calcule le score pondéré et conserve les résultats des règles.

        :param policy: Politique contenant les étapes de scoring.
        :type policy: DecisionPolicy
        :param left: Lignes du jeu gauche, numérotées à partir de 1.
        :type left: tuple[int, ...]
        :param right: Lignes du jeu droit, numérotées à partir de 1.
        :type right: tuple[int, ...]

        :returns: Score, résultats par règle et champs absents.
        :rtype: tuple[Decimal, dict[str, RuleResult], dict[str, tuple[str, ...]]]
        """
        score = Decimal(0)
        results: dict[str, RuleResult] = {}
        missing_fields: dict[str, tuple[str, ...]] = {}
        for step in policy.rules:
            names = self._rule_names(step)
            for name in names:
                if name not in results:
                    results[name], missing = self._rule(name, left, right)
                    if missing:
                        missing_fields[name] = missing
            if self._condition_met(step.logic, names, results):
                score += self._decimal(step.weight)
                if step.stop:
                    break
        return score, results, missing_fields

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
    ) -> tuple[RuleResult, tuple[str, ...]]:
        """Évalue une règle pour une combinaison de lignes.

        :param name: Identifiant de la règle à exécuter.
        :type name: str
        :param left: Lignes du jeu gauche.
        :type left: tuple[int, ...]
        :param right: Lignes du jeu droit.
        :type right: tuple[int, ...]

        :returns: Résultat de la règle et noms des champs manquants.
        :rtype: tuple[RuleResult, tuple[str, ...]]

        :raises ReconciliationError: Si une valeur ou une opération est invalide.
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
            if missing:
                return "not_evaluable", missing
            return ("passed" if self._apply_rule(rule, lval, rval) else "failed"), ()
        except (ValueError, TypeError, ArithmeticError, re.error) as error:
            raise ReconciliationError(
                f"Règle {name}, lignes gauche {left}, droite {right} : {error}"
            ) from error

    def _apply_rule(self, rule: Rule, left: Value, right: Value) -> bool:
        """Applique une règle métier aux deux valeurs extraites.

        :param rule: Règle à exécuter.
        :type rule: Rule
        :param left: Valeur du côté gauche.
        :type left: Value
        :param right: Valeur du côté droit.
        :type right: Value

        :returns: Résultat booléen de la règle.
        :rtype: bool

        :raises ReconciliationError: Si le résultat de la règle n'est pas booléen.
        """
        parameters = dict(rule.parameters)
        if rule.operation == "numeric_tolerance":
            if "type" in parameters:
                if "type_" in parameters:
                    raise ReconciliationError("Utiliser type ou type_, mais pas les deux.")
                parameters["type_"] = parameters.pop("type")
            if "value" in parameters:
                tolerance = self._decimal(parameters["value"])
                parameters["value"] = (
                    float(tolerance) if parameters.get("type_") == "RELATIVE" else tolerance
                )
        instance = self._rule_instance(rule.operation, left, right)
        method = getattr(instance, MAPPER[rule.operation].__name__)
        result: object = method(**parameters)
        if not isinstance(result, bool):
            raise ReconciliationError("La règle doit retourner un booléen.")
        return result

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
    document: ModelDocument, left: JsonDataset, right: JsonDataset, *, max_candidates: int = 10_000
) -> list[CandidateDecision]:
    """Rapproche deux jeux Silver selon le modèle et la limite indiqués."""
    return Reconciler(document, left, right).run(max_candidates=max_candidates)
