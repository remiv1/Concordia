"""Diagnostic des modèles sans exécution ni persistance.

.. class::
    - `ModelValidator`: Vérifie la structure et les références d'un modèle.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import inspect
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Literal, TypeVar, cast, get_origin, get_type_hints

from pydantic import BaseModel, TypeAdapter, ValidationError

from functions.rules import MAPPER as RULES
from functions.rules.stringal import SIMILARITY_ALGORITHMS
from functions.transformation import MAPPER as TRANSFORMATIONS
from functions.transformation import get_class_and_method
from functions.transformation.general import CAST_TYPES, General, RoundingType
from personalized.registry import functions
from models.contracts.model import (
    DecisionPolicy,
    Grouping,
    Mapping,
    ModelStructure,
    Operation,
    Rule,
    Sources,
    Transformation,
)

type Diagnostic = dict[str, Any]
type Location = tuple[str | int, ...]
SectionItem = TypeVar("SectionItem", bound=BaseModel)


class ModelValidator:
    """Vérifie les sections du modèle et collecte les diagnostics localisés.

    .. methods::
        - `validate`: Valide un document complet et renvoie ses diagnostics.
        - `validate_rule`: Valide une règle sans charger le document complet.
    """

    def __init__(self) -> None:
        """Initialise le validateur avec une liste de diagnostics vide."""
        self._errors: list[Diagnostic] = []

    def validate(self, document: dict[str, Any]) -> list[Diagnostic]:
        """Liste les erreurs du document sans recopier les données d'entrée."""
        self._errors = []
        self._validate_structure(document)

        sources = self._section(document, "sources", Sources)
        transformations = self._section_items(document, "transformations", Transformation)
        mappings = self._section_items(document, "mapping", Mapping)
        rules = self._section_items(document, "rules", Rule)
        policy = self._section(document, "decision_policy", DecisionPolicy)
        grouping = self._section(document, "grouping", Grouping)

        fields = self._source_fields(sources)
        self._transformation_references(fields, transformations)
        complete_fields = (
            fields if transformations is not None and all(
                item is not None for item in transformations
            ) else {}
        )
        mapping_ids = self._mapping_references(complete_fields, mappings)
        self._rule_references(mappings, mapping_ids, rules, policy)
        self._grouping_references(grouping, complete_fields, mappings, rules)

        if transformations is not None:
            self._transformation_operations(transformations)
        if rules is not None:
            self._rule_operations(rules)
        return self._errors

    @classmethod
    def validate_rule(cls, rule: Rule, location: Location) -> list[Diagnostic]:
        """Vérifie une opération de règle sans charger le document complet."""
        validator = cls()
        validator._rule_operation(rule, location)
        return validator._errors

    def _validate_structure(self, document: dict[str, Any]) -> None:
        """Valide la structure générale du document et mémorise ses erreurs.

        :param document: Document de modèle à vérifier.
        :type document: dict[str, Any]
        """
        try:
            ModelStructure.model_validate(document)
        except ValidationError as error:
            self._errors.extend({
                "loc": ["body", *item["loc"]], "msg": item["msg"], "type": item["type"]
            } for item in error.errors(include_url=False))

    def _add_error(self, location: Location, message: str) -> None:
        """Ajoute un diagnostic associé à un emplacement du document.

        :param location: Chemin de la donnée en erreur.
        :type location: Location
        :param message: Description de l'erreur.
        :type message: str
        """
        self._errors.append({"loc": ["body", *location], "msg": message, "type": "value_error"})

    @staticmethod
    def _section(
        document: dict[str, Any], name: str, model: type[SectionItem]
    ) -> SectionItem | None:
        """Valide une section unique du document sans propager les erreurs Pydantic.

        :param document: Document contenant la section.
        :type document: dict[str, Any]
        :param name: Nom de la section à extraire.
        :type name: str
        :param model: Modèle Pydantic de la section.
        :type model: type[SectionItem]

        :returns: Section validée, ou ``None`` si elle est absente ou invalide.
        :rtype: SectionItem | None
        """
        if name not in document:
            return None
        try:
            return model.model_validate(document[name], strict=True)
        except ValidationError:
            return None

    @staticmethod
    def _section_items(
        document: dict[str, Any], name: str, model: type[SectionItem]
    ) -> list[SectionItem | None] | None:
        """Valide les éléments d'une section sous forme de liste.

        :param document: Document contenant la section.
        :type document: dict[str, Any]
        :param name: Nom de la section à extraire.
        :type name: str
        :param model: Modèle Pydantic de chaque élément.
        :type model: type[SectionItem]

        :returns: Éléments validés, avec ``None`` pour les entrées invalides,
        ou ``None`` si la section n'est pas une liste.
        :rtype: list[SectionItem | None] | None
        """
        raw = document.get(name)
        if not isinstance(raw, list):
            return None
        entries: list[SectionItem | None] = []
        for item in cast(list[object], raw):
            try:
                entries.append(model.model_validate(item, strict=True))
            except ValidationError:
                entries.append(None)
        return entries

    def _source_fields(self, sources: Sources | None) -> dict[str, set[str]]:
        """Collecte les noms de champs déclarés pour les deux sources.

        :param sources: Déclaration des sources, si elle est valide.
        :type sources: Sources | None

        :returns: Noms des champs indexés par côté.
        :rtype: dict[str, set[str]]
        """
        fields: dict[str, set[str]] = {}
        if sources is None:
            return fields
        for side in ("left", "right"):
            fields[side] = set()
            for index, field in enumerate(getattr(sources, side).fields):
                if field.name in fields[side]:
                    self._add_error(
                        ("sources", side, "fields", index, "name"),
                        f"Champ dupliqué : {field.name}.",
                    )
                fields[side].add(field.name)
        return fields

    def _transformation_references(
        self,
        fields: dict[str, set[str]],
        transformations: list[Transformation | None] | None
    ) -> None:
        """Vérifie les références des transformations et ajoute leurs sorties.

        :param fields: Champs connus pour chaque source.
        :type fields: dict[str, set[str]]
        :param transformations: Transformations valides ou entrées invalides.
        :type transformations: list[Transformation | None] | None
        """
        if transformations is None:
            return
        for index, transformation in enumerate(transformations):
            if transformation is not None and fields:
                self._transformation_fields(fields, transformation, index)

    def _transformation_fields(
        self, fields: dict[str, set[str]], transformation: Transformation, index: int
    ) -> None:
        """Vérifie les champs d'entrée d'une transformation et enregistre sa sortie.

        :param fields: Champs connus pour chaque source.
        :type fields: dict[str, set[str]]
        :param transformation: Transformation à examiner.
        :type transformation: Transformation
        :param index: Position de la transformation dans le document.
        :type index: int
        """
        names = [transformation.input] \
            if transformation.input is not None \
            else transformation.inputs or []
        for name in names:
            if name not in fields[transformation.source]:
                self._add_error(
                    (
                        "transformations", index,
                        "input" if transformation.input is not None else "inputs",
                    ),
                    f"Champ inconnu dans la source {transformation.source} : {name}.",
                )
        if transformation.output:
            fields[transformation.source].add(transformation.output)

    def _mapping_references(
        self, fields: dict[str, set[str]], mappings: list[Mapping | None] | None
    ) -> set[str]:
        """Vérifie les identifiants, paires et champs des mappings.

        :param fields: Champs connus pour chaque source.
        :type fields: dict[str, set[str]]
        :param mappings: Mappings valides ou entrées invalides.
        :type mappings: list[Mapping | None] | None

        :returns: Identifiants de mapping rencontrés.
        :rtype: set[str]
        """
        mapping_ids: set[str] = set()
        pairs: set[tuple[str, str]] = set()
        if mappings is None:
            return mapping_ids
        for index, mapping in enumerate(mappings):
            if mapping is None:
                continue
            pair = (mapping.left, mapping.right)
            if mapping.id in mapping_ids or pair in pairs:
                self._add_error(("mapping", index), "Identifiant ou paire de mapping dupliqué.")
            if fields:
                self._mapping_fields(fields, mapping, index)
            mapping_ids.add(mapping.id)
            pairs.add(pair)
        return mapping_ids

    def _mapping_fields(self, fields: dict[str, set[str]], mapping: Mapping, index: int) -> None:
        """Vérifie que les deux champs d'un mapping existent dans leurs sources.

        :param fields: Champs connus pour chaque source.
        :type fields: dict[str, set[str]]
        :param mapping: Mapping à vérifier.
        :type mapping: Mapping
        :param index: Position du mapping dans le document.
        :type index: int
        """
        for side, name in (("left", mapping.left), ("right", mapping.right)):
            if name not in fields[side]:
                self._add_error(("mapping", index, side), f"Champ inconnu : {name}.")

    def _rule_references(
        self,
        mappings: list[Mapping | None] | None,
        mapping_ids: set[str],
        rules: list[Rule | None] | None,
        policy: DecisionPolicy | None,
    ) -> None:
        """Vérifie les références de mappings et de règles dans la politique.

        :param mappings: Mappings déclarés dans le document.
        :type mappings: list[Mapping | None] | None
        :param mapping_ids: Identifiants de mapping connus.
        :type mapping_ids: set[str]
        :param rules: Règles déclarées dans le document.
        :type rules: list[Rule | None] | None
        :param policy: Politique de décision, si elle est valide.
        :type policy: DecisionPolicy | None
        """
        if rules is None:
            return
        rule_ids: set[str] = set()
        complete_mappings = mappings is not None and all(item is not None for item in mappings)
        for index, rule in enumerate(rules):
            if rule is None:
                continue
            if rule.id in rule_ids:
                self._add_error(("rules", index, "id"), f"Règle dupliquée : {rule.id}.")
            if complete_mappings and rule.mapping not in mapping_ids:
                self._add_error(("rules", index, "mapping"), f"Mapping inconnu : {rule.mapping}.")
            rule_ids.add(rule.id)
        if policy is not None and all(rule is not None for rule in rules):
            self._policy_references(policy, rule_ids)

    def _policy_references(self, policy: DecisionPolicy, rule_ids: set[str]) -> None:
        """Vérifie que les règles de la politique sont déclarées.

        :param policy: Politique de décision à vérifier.
        :type policy: DecisionPolicy
        :param rule_ids: Identifiants de règle connus.
        :type rule_ids: set[str]
        """
        for index, item in enumerate(policy.rules):
            for name in [item.rule] if item.rule is not None else item.rules or []:
                if name not in rule_ids:
                    self._add_error(
                        ("decision_policy", "rules", index), f"Règle inconnue : {name}."
                    )

    def _grouping_references(
        self,
        grouping: Grouping | None,
        fields: dict[str, set[str]],
        mappings: list[Mapping | None] | None,
        rules: list[Rule | None] | None,
    ) -> None:
        """Vérifie les références utilisées par la configuration de groupement.

        :param grouping: Configuration de groupement, si elle est valide.
        :type grouping: Grouping | None
        :param fields: Champs connus pour chaque source.
        :type fields: dict[str, set[str]]
        :param mappings: Mappings déclarés dans le document.
        :type mappings: list[Mapping | None] | None
        :param rules: Règles déclarées dans le document.
        :type rules: list[Rule | None] | None
        """
        if grouping is None or rules is None or mappings is None:
            return
        if any(item is None for item in (*mappings, *rules)):
            return
        for location, message in grouping.reference_errors(
            fields,
            [item for item in mappings if item is not None],
            [item for item in rules if item is not None],
        ):
            self._add_error(("grouping", *location), message)

    def _transformation_operations(self, transformations: list[Transformation | None]) -> None:
        """Vérifie les opérations de toutes les transformations valides.

        :param transformations: Transformations et entrées invalides du document.
        :type transformations: list[Transformation | None]
        """
        for index, transformation in enumerate(transformations):
            if transformation is None:
                continue
            for operation_index, operation in enumerate(transformation.pipeline):
                self._transformation_operation(
                    transformation,
                    operation,
                    ("transformations", index, "pipeline", operation_index),
                    operation_index == len(transformation.pipeline) - 1,
                )

    def _transformation_operation(
        self,
        transformation: Transformation,
        operation: Operation,
        location: Location,
        is_last: bool,
    ) -> None:
        """Vérifie une opération de transformation et ses paramètres.

        :param transformation: Transformation contenant l'opération.
        :type transformation: Transformation
        :param operation: Opération à valider.
        :type operation: Operation
        :param location: Emplacement de l'opération dans le document.
        :type location: Location
        :param is_last: Indique si l'opération termine la pipeline.
        :type is_last: bool
        """
        custom = None
        if operation.operation in TRANSFORMATIONS:
            cls, name = get_class_and_method(operation.operation)
            method = getattr(cls, name)
        else:
            custom = functions("TRANSFORMATIONS").get(operation.operation)
            method = custom
        if method is None:
            self._add_error(
                (*location, "operation"), f"Opération inconnue : {operation.operation}."
            )
            return
        parameters = dict(operation.parameters)
        fields = set(transformation.inputs or [])
        if transformation.inputs is not None:
            self._nary_parameters(parameters, fields, location, is_last)
        if operation.operation == "cast":
            self._cast_parameters(parameters, (*location, "parameters"))
        elif operation.operation == "regex_replace":
            self._regex_parameter(parameters, "pattern", (*location, "parameters"))
        self._parameters(
            method, parameters, (*location, "parameters"), fields,
            custom_inputs=1 if custom is not None else 0,
        )

    def _nary_parameters(
        self, parameters: dict[str, Any], fields: set[str], location: Location, is_last: bool
    ) -> None:
        """Vérifie les références aux champs pour une opération n-aire.

        :param parameters: Paramètres modifiables de l'opération.
        :type parameters: dict[str, Any]
        :param fields: Noms des champs d'entrée autorisés.
        :type fields: set[str]
        :param location: Emplacement de l'opération dans le document.
        :type location: Location
        :param is_last: Indique si l'opération termine la pipeline.
        :type is_last: bool
        """
        values = parameters.pop("values", None)
        if values is None:
            value = parameters.pop("value", None)
            if not isinstance(value, str) or value not in fields:
                self._add_error(
                    (*location, "parameters", "value"), "value doit référencer un champ inputs."
                )
            return
        if not isinstance(values, list) or not values or any(
            not isinstance(name, str) or name not in fields for name in cast(list[object], values)
        ):
            self._add_error(
                (*location, "parameters", "values"), "values doit référencer des champs inputs."
            )
        if is_last:
            self._add_error(
                location, "La dernière opération n-aire doit produire une valeur unique."
            )

    def _cast_parameters(self, parameters: dict[str, Any], location: Location) -> None:
        """Vérifie les paramètres propres à une opération de conversion de type.

        :param parameters: Paramètres de conversion à valider.
        :type parameters: dict[str, Any]
        :param location: Emplacement des paramètres dans le document.
        :type location: Location
        """
        target = parameters.get("target_type")
        if not isinstance(target, str) or target not in CAST_TYPES:
            self._add_error((*location, "target_type"), "Type cible de cast inconnu.")
            return
        rounding = parameters.get("rounding")
        if rounding is not None and rounding not in ("truncate", "ceiling", "floor"):
            self._add_error((*location, "rounding"), "Mode d'arrondi inconnu.")
            return
        target_type = CAST_TYPES[target]
        try:
            General.validate_cast_parameters(
                target_type,
                RoundingType(rounding) if rounding is not None else None,
                parameters.get("precision"),
                parameters.get("scale"),
                parameters.get("format_"),
            )
        except ValueError as error:
            self._add_error(location, str(error))
        if target_type is Decimal:
            self._decimal_parameters(parameters, location)
        if target_type in (date, datetime) and parameters.get("format_") is None:
            self._add_error(
                (*location, "format_"), "format_ est requis pour une conversion de date."
            )

    def _decimal_parameters(self, parameters: dict[str, Any], location: Location) -> None:
        """Vérifie la cohérence de la précision et de l'échelle décimales.

        :param parameters: Paramètres de conversion décimale.
        :type parameters: dict[str, Any]
        :param location: Emplacement des paramètres dans le document.
        :type location: Location
        """
        precision = parameters.get("precision")
        scale = parameters.get("scale")
        if not isinstance(precision, int) or not isinstance(scale, int):
            self._add_error(location, "precision et scale entiers sont requis pour Decimal.")
        elif precision <= 0 or scale < 0 or scale > precision:
            self._add_error(location, "precision et scale sont incompatibles.")

    def _rule_operations(self, rules: list[Rule | None]) -> None:
        """Vérifie les opérations des règles valides.

        :param rules: Règles déclarées et entrées invalides du document.
        :type rules: list[Rule | None]
        """
        for index, rule in enumerate(rules):
            if rule is not None:
                self._rule_operation(rule, ("rules", index))

    def _rule_operation(self, rule: Rule, location: Location) -> None:
        """Vérifie l'opération et les paramètres d'une règle.

        :param rule: Règle à valider.
        :type rule: Rule
        :param location: Emplacement de la règle dans le document.
        :type location: Location
        """
        if rule.personalized:
            method = functions("RULES").get(rule.operation)
            if method is None:
                self._add_error((*location, "operation"), "Règle personnalisée inconnue.")
            else:
                self._parameters(
                    method, rule.parameters, (*location, "parameters"), custom_inputs=2,
                )
            return
        if rule.operation not in RULES:
            self._add_error(
                (*location, "operation"), f"Opération de règle inconnue : {rule.operation}."
            )
            return
        parameters = dict(rule.parameters)
        if rule.operation == "numeric_tolerance" and "type" in parameters:
            if "type_" in parameters:
                self._add_error(
                    (*location, "parameters"), "Utiliser type ou type_, mais pas les deux."
                )
                return
            parameters["type_"] = parameters.pop("type")
        self._parameters(RULES[rule.operation], parameters, (*location, "parameters"))
        if rule.operation == "regex_match":
            self._regex_parameter(parameters, "regex_expression", (*location, "parameters"))
        elif rule.operation == "string_similarity":
            self._similarity_parameters(parameters, location)

    def _similarity_parameters(self, parameters: dict[str, Any], location: Location) -> None:
        """Vérifie les paramètres de seuil et d'algorithme de similarité.

        :param parameters: Paramètres de l'opération de similarité.
        :type parameters: dict[str, Any]
        :param location: Emplacement de la règle dans le document.
        :type location: Location
        """
        threshold = parameters.get("threshold")
        if (
            isinstance(threshold, (int, float))
            and not isinstance(threshold, bool)
            and not 0 <= threshold <= 1
        ):
            self._add_error(
                (*location, "parameters", "threshold"), "Le seuil doit être compris entre 0 et 1."
            )
        algorithm = parameters.get("algorithm", "levenshtein")
        if isinstance(algorithm, str) and algorithm not in SIMILARITY_ALGORITHMS:
            self._add_error(
                (*location, "parameters", "algorithm"),
                "Algorithme de similarité non pris en charge.",
            )

    def _regex_parameter(self, parameters: dict[str, Any], name: str, location: Location) -> None:
        """Vérifie qu'un paramètre de texte constitue une expression régulière valide.

        :param parameters: Paramètres à inspecter.
        :type parameters: dict[str, Any]
        :param name: Nom du paramètre contenant l'expression.
        :type name: str
        :param location: Emplacement des paramètres dans le document.
        :type location: Location
        """
        value = parameters.get(name)
        if not isinstance(value, str):
            return
        try:
            re.compile(value)
        except re.error as error:
            self._add_error((*location, name), f"Expression régulière invalide : {error}.")

    def _parameters(
        self,
        method: Callable[..., Any],
        parameters: dict[str, Any],
        location: Location,
        references: set[str] | None = None,
        *,
        custom_inputs: int = 0,
    ) -> None:
        """Compare les paramètres fournis à la signature de la méthode cible.

        :param method: Méthode dont la signature définit les paramètres valides.
        :type method: Callable[..., Any]
        :param parameters: Paramètres fournis par le document.
        :type parameters: dict[str, Any]
        :param location: Emplacement des paramètres dans le document.
        :type location: Location
        :param references: Valeurs textuelles pouvant référencer des champs.
        :type references: set[str] | None
        """
        remaining = dict(parameters)
        hints = get_type_hints(method, include_extras=True)
        for index, (name, parameter) in enumerate(inspect.signature(method).parameters.items()):
            if index < custom_inputs or (not custom_inputs and name == "self"):
                continue
            if name not in remaining:
                if parameter.default is inspect.Parameter.empty:
                    self._add_error((*location, name), f"Paramètre requis : {name}.")
                continue
            value = remaining.pop(name)
            if references is not None and isinstance(value, str) and value in references:
                continue
            self._validate_parameter(name, value, hints, location, custom=bool(custom_inputs))
        for name in remaining:
            self._add_error((*location, name), f"Paramètre inconnu : {name}.")

    def _validate_parameter(
        self,
        name: str,
        value: Any,
        hints: dict[str, Any],
        location: Location,
        *,
        custom: bool,
    ) -> None:
        if not custom:
            self._check_parameter_type(name, value, hints.get(name), location)
            return
        try:
            TypeAdapter(hints[name]).validate_python(value)
        except ValidationError:
            self._add_error((*location, name), f"Type invalide pour {name}.")

    def _check_parameter_type(
        self, name: str, value: Any, annotation: Any, location: Location
    ) -> None:
        """Vérifie strictement le type d'un paramètre annoté.

        :param name: Nom du paramètre.
        :type name: str
        :param value: Valeur fournie.
        :type value: Any
        :param annotation: Type attendu par la méthode cible.
        :type annotation: Any
        :param location: Emplacement des paramètres dans le document.
        :type location: Location
        """
        if annotation is None or (
            annotation not in (str, int, float, bool) and get_origin(annotation) is not Literal
        ):
            return
        try:
            TypeAdapter(annotation).validate_python(value, strict=True)
        except ValidationError:
            self._add_error((*location, name), f"Type invalide pour {name}.")
