"""Diagnostic des modèles sans exécution ni persistance."""
from __future__ import annotations

import inspect
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Literal, TypeVar, cast, get_origin, get_type_hints

from pydantic import BaseModel, TypeAdapter, ValidationError

from functions.rules import MAPPER as RULES
from functions.transformation import MAPPER as TRANSFORMATIONS
from functions.transformation import get_class_and_method
from functions.transformation.general import General, RoundingType
from models.contracts.model import (
    DecisionPolicy,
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


def _add_error(errors: list[Diagnostic], location: Location, message: str) -> None:
    errors.append({"loc": ["body", *location], "msg": message, "type": "value_error"})


def _check_parameter_type(
    errors: list[Diagnostic], name: str, value: Any, annotation: Any, location: Location
) -> None:
    if annotation is None or (
        annotation not in (str, int, float, bool) and get_origin(annotation) is not Literal
    ):
        return
    try:
        TypeAdapter(annotation).validate_python(value, strict=True)
    except ValidationError:
        _add_error(errors, (*location, name), f"Type invalide pour {name}.")


def _parameters(
    method: Callable[..., Any],
    parameters: dict[str, Any],
    location: Location,
    references: set[str] | None = None,
) -> list[Diagnostic]:
    errors: list[Diagnostic] = []
    remaining = dict(parameters)
    for name, parameter in inspect.signature(method).parameters.items():
        if name == "self":
            continue
        if name not in remaining:
            if parameter.default is inspect.Parameter.empty:
                _add_error(errors, (*location, name), f"Paramètre requis : {name}.")
            continue
        value = remaining.pop(name)
        if references is not None and isinstance(value, str) and value in references:
            continue
        _check_parameter_type(errors, name, value, get_type_hints(method).get(name), location)
    for name in remaining:
        _add_error(errors, (*location, name), f"Paramètre inconnu : {name}.")
    return errors


def _cast_parameters(parameters: dict[str, Any], location: Location) -> list[Diagnostic]:
    errors: list[Diagnostic] = []
    types: dict[str, type[Any]] = {
        "str": str, "string": str, "bool": bool, "boolean": bool,
        "int": int, "integer": int, "float": float, "decimal": Decimal,
        "date": date, "datetime": datetime,
    }
    target = parameters.get("target_type")
    if not isinstance(target, str) or target not in types:
        _add_error(errors, (*location, "target_type"), "Type cible de cast inconnu.")
        return errors
    rounding = parameters.get("rounding")
    if rounding is not None and rounding not in ("truncate", "ceiling", "floor"):
        _add_error(errors, (*location, "rounding"), "Mode d'arrondi inconnu.")
        return errors
    target_type = types[target]
    try:
        General.validate_cast_parameters(
            target_type,
            RoundingType(rounding) if rounding is not None else None,
            parameters.get("precision"),
            parameters.get("scale"),
            parameters.get("format_"),
        )
    except ValueError as error:
        _add_error(errors, location, str(error))
    if target_type is Decimal:
        precision = parameters.get("precision")
        scale = parameters.get("scale")
        if not isinstance(precision, int) or not isinstance(scale, int):
            _add_error(errors, location, "precision et scale entiers sont requis pour Decimal.")
        elif precision <= 0 or scale < 0 or scale > precision:
            _add_error(errors, location, "precision et scale sont incompatibles.")
    if target_type in (date, datetime) and parameters.get("format_") is None:
        _add_error(
            errors, (*location, "format_"), "format_ est requis pour une conversion de date."
        )
    return errors


def _regex_parameter(
    parameters: dict[str, Any], name: str, location: Location
) -> list[Diagnostic]:
    value = parameters.get(name)
    if not isinstance(value, str):
        return []
    try:
        re.compile(value)
    except re.error as error:
        errors: list[Diagnostic] = []
        _add_error(errors, (*location, name), f"Expression régulière invalide : {error}.")
        return errors
    return []


def _nary_parameters(
    errors: list[Diagnostic],
    parameters: dict[str, Any],
    fields: set[str],
    location: Location,
    is_last: bool,
) -> None:
    values = parameters.pop("values", None)
    if values is None:
        value = parameters.pop("value", None)
        if not isinstance(value, str) or value not in fields:
            _add_error(
                errors, (*location, "parameters", "value"), "value doit référencer un champ inputs."
            )
        return
    if not isinstance(values, list) or not values or any(
        not isinstance(field, str) or field not in fields
        for field in cast(list[object], values)
    ):
        _add_error(
            errors, (*location, "parameters", "values"), "values doit référencer des champs inputs."
        )
    if is_last:
        _add_error(
            errors, location, "La dernière opération n-aire doit produire une valeur unique."
        )


def _transformation_operation(
    errors: list[Diagnostic],
    transformation: Transformation,
    operation: Operation,
    location: Location,
    is_last: bool,
) -> None:
    if operation.operation not in TRANSFORMATIONS:
        _add_error(errors, (*location, "operation"), f"Opération inconnue : {operation.operation}.")
        return
    cls, name = get_class_and_method(operation.operation)
    method = getattr(cls, name)
    parameters = dict(operation.parameters)
    fields = set(transformation.inputs or [])
    if transformation.inputs is not None:
        _nary_parameters(errors, parameters, fields, location, is_last)
    if operation.operation == "cast":
        errors.extend(_cast_parameters(parameters, (*location, "parameters")))
    if operation.operation == "regex_replace":
        errors.extend(_regex_parameter(parameters, "pattern", (*location, "parameters")))
    errors.extend(_parameters(method, parameters, (*location, "parameters"), fields))


def _transformation_operations(
    transformations: list[Transformation | None],
) -> list[Diagnostic]:
    errors: list[Diagnostic] = []
    for index, transformation in enumerate(transformations):
        if transformation is None:
            continue
        for operation_index, operation in enumerate(transformation.pipeline):
            _transformation_operation(
                errors,
                transformation,
                operation,
                ("transformations", index, "pipeline", operation_index),
                operation_index == len(transformation.pipeline) - 1,
            )
    return errors


def _source_fields(errors: list[Diagnostic], sources: Sources | None) -> dict[str, set[str]]:
    fields: dict[str, set[str]] = {}
    if sources is None:
        return fields
    for side in ("left", "right"):
        fields[side] = set()
        for index, field in enumerate(getattr(sources, side).fields):
            if field.name in fields[side]:
                _add_error(
                    errors, ("sources", side, "fields", index, "name"),
                    f"Champ dupliqué : {field.name}.",
                )
            fields[side].add(field.name)
    return fields


def _transformation_fields(
    errors: list[Diagnostic],
    fields: dict[str, set[str]],
    transformation: Transformation,
    index: int,
) -> None:
    names = [transformation.input] \
        if transformation.input is not None \
        else transformation.inputs or []
    for name in names:
        if name not in fields[transformation.source]:
            _add_error(
                errors,
                (
                    "transformations", index,
                    "input" if transformation.input is not None else "inputs",
                ),
                f"Champ inconnu dans la source {transformation.source} : {name}.",
            )
    if transformation.output:
        fields[transformation.source].add(transformation.output)


def _transformation_references(
    errors: list[Diagnostic],
    fields: dict[str, set[str]],
    transformations: list[Transformation | None] | None,
) -> None:
    if transformations is None:
        return
    for index, transformation in enumerate(transformations):
        if transformation is None or not fields:
            continue
        _transformation_fields(errors, fields, transformation, index)


def _mapping_fields(
    errors: list[Diagnostic], fields: dict[str, set[str]], mapping: Mapping, index: int
) -> None:
    for side in ("left", "right"):
        name = getattr(mapping, side)
        if name not in fields[side]:
            _add_error(errors, ("mapping", index, side), f"Champ inconnu : {name}.")


def _mapping_references(
    errors: list[Diagnostic],
    fields: dict[str, set[str]],
    transformations: list[Transformation | None] | None,
    mappings: list[Mapping | None] | None,
) -> set[str]:
    mapping_ids: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    if mappings is None:
        return mapping_ids
    check_fields = bool(fields) and transformations is not None and all(
        item is not None for item in transformations
    )
    for index, mapping in enumerate(mappings):
        if mapping is None:
            continue
        pair = (mapping.left, mapping.right)
        if mapping.id in mapping_ids or pair in pairs:
            _add_error(errors, ("mapping", index), "Identifiant ou paire de mapping dupliqué.")
        if check_fields:
            _mapping_fields(errors, fields, mapping, index)
        mapping_ids.add(mapping.id)
        pairs.add(pair)
    return mapping_ids


def _policy_references(
    errors: list[Diagnostic], policy: DecisionPolicy, rule_ids: set[str]
) -> None:
    for index, item in enumerate(policy.rules):
        for name in [item.rule] if item.rule is not None else item.rules or []:
            if name not in rule_ids:
                _add_error(errors, ("decision_policy", "rules", index), f"Règle inconnue : {name}.")


def _rule_references(
    errors: list[Diagnostic],
    mappings: list[Mapping | None] | None,
    mapping_ids: set[str],
    rules: list[Rule | None] | None,
    policy: DecisionPolicy | None,
) -> None:
    if rules is None:
        return
    rule_ids: set[str] = set()
    complete_mappings = mappings is not None and all(item is not None for item in mappings)
    for index, rule in enumerate(rules):
        if rule is None:
            continue
        if rule.id in rule_ids:
            _add_error(errors, ("rules", index, "id"), f"Règle dupliquée : {rule.id}.")
        if complete_mappings and rule.mapping not in mapping_ids:
            _add_error(errors, ("rules", index, "mapping"), f"Mapping inconnu : {rule.mapping}.")
        rule_ids.add(rule.id)
    if policy is None or any(rule is None for rule in rules):
        return
    _policy_references(errors, policy, rule_ids)


def _references(
    sources: Sources | None,
    transformations: list[Transformation | None] | None,
    mappings: list[Mapping | None] | None,
    rules: list[Rule | None] | None,
    policy: DecisionPolicy | None,
) -> list[Diagnostic]:
    errors: list[Diagnostic] = []
    fields = _source_fields(errors, sources)
    _transformation_references(errors, fields, transformations)
    mapping_ids = _mapping_references(errors, fields, transformations, mappings)
    _rule_references(errors, mappings, mapping_ids, rules, policy)
    return errors


def _section(document: dict[str, Any], name: str, model: type[SectionItem]) -> SectionItem | None:
    if name not in document:
        return None
    try:
        return model.model_validate(document[name], strict=True)
    except ValidationError:
        return None


def _section_items(
    document: dict[str, Any], name: str, model: type[SectionItem]
) -> list[SectionItem | None] | None:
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


def _similarity_parameters(
    errors: list[Diagnostic], parameters: dict[str, Any], location: Location
) -> None:
    threshold = parameters.get("threshold")
    if (
        isinstance(threshold, (int, float))
        and not isinstance(threshold, bool)
        and not 0 <= threshold <= 1
    ):
        _add_error(
            errors,
            (*location, "parameters", "threshold"),
            "Le seuil doit être compris entre 0 et 1.",
        )
    algorithm = parameters.get("algorithm", "levenshtein")
    if isinstance(algorithm, str) and algorithm != "levenshtein":
        _add_error(
            errors, (*location, "parameters", "algorithm"),
            "Algorithme de similarité non pris en charge.",
        )


def _rule_operation(errors: list[Diagnostic], rule: Rule, location: Location) -> None:
    if rule.personalized:
        _add_error(
            errors, (*location, "operation"),
            "La validation des règles personnalisées n'est pas disponible.",
        )
        return
    if rule.operation not in RULES:
        _add_error(
            errors, (*location, "operation"), f"Opération de règle inconnue : {rule.operation}."
        )
        return
    parameters = dict(rule.parameters)
    if rule.operation == "numeric_tolerance" and "type" in parameters:
        if "type_" in parameters:
            _add_error(
                errors, (*location, "parameters"), "Utiliser type ou type_, mais pas les deux."
            )
        else:
            parameters["type_"] = parameters.pop("type")
    errors.extend(_parameters(RULES[rule.operation], parameters, (*location, "parameters")))
    if rule.operation == "regex_match":
        errors.extend(_regex_parameter(parameters, "regex_expression", (*location, "parameters")))
    if rule.operation == "string_similarity":
        _similarity_parameters(errors, parameters, location)


def _rule_operations(rules: list[Rule | None]) -> list[Diagnostic]:
    errors: list[Diagnostic] = []
    for index, rule in enumerate(rules):
        if rule is not None:
            _rule_operation(errors, rule, ("rules", index))
    return errors


def validate_model(document: dict[str, Any]) -> list[Diagnostic]:
    """Liste les erreurs de structure, de références et d'opérations vérifiables.

    Args:
        document: Document reçu de l'API.

    Returns:
        Diagnostics localisés, sans recopier les données d'entrée.
    """
    errors: list[Diagnostic] = []
    try:
        ModelStructure.model_validate(document)
    except ValidationError as error:
        errors.extend({
            "loc": ["body", *item["loc"]], "msg": item["msg"], "type": item["type"]
        } for item in error.errors(include_url=False))

    sources = _section(document, "sources", Sources)
    transformations = _section_items(document, "transformations", Transformation)
    mappings = _section_items(document, "mapping", Mapping)
    rules = _section_items(document, "rules", Rule)
    policy = _section(document, "decision_policy", DecisionPolicy)
    errors.extend(_references(sources, transformations, mappings, rules, policy))
    if transformations is not None:
        errors.extend(_transformation_operations(transformations))
    if rules is not None:
        errors.extend(_rule_operations(rules))
    return errors
