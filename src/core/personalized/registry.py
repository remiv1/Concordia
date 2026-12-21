"""Contrats des fonctions déclarées par l'administrateur."""
from __future__ import annotations

from collections.abc import Callable
from functools import cache
from importlib import import_module
from inspect import Parameter, signature
from os import getenv
from typing import Any, cast, get_args, get_type_hints

from pydantic import TypeAdapter


def _untyped(annotation: object) -> bool:
    return annotation is Any or annotation is object or any(
        _untyped(item) for item in get_args(annotation)
    )


def _validate_contract(name: str, function: Callable[..., Any], *, rule: bool) -> None:
    parameters = list(signature(function).parameters.values())
    hints = get_type_hints(function, include_extras=True)
    count = 2 if rule else 1
    inputs, options = parameters[:count], parameters[count:]
    positional = (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)
    if (
        len(inputs) != count
        or any(p.kind not in positional for p in inputs)
        or any(p.kind != Parameter.KEYWORD_ONLY for p in options)
    ):
        raise ValueError(f"Contrat incomplet ou invalide pour {name}.")
    if any(p.name not in hints for p in parameters) or "return" not in hints:
        raise ValueError(f"Contrat incomplet ou invalide pour {name}.")
    if rule and hints["return"] is not bool:
        raise ValueError(f"La règle {name} doit déclarer un retour booléen.")
    for annotation in hints.values():
        if _untyped(annotation):
            raise ValueError(f"Le contrat de {name} doit préciser tous ses types.")
        TypeAdapter(annotation).json_schema()


@cache
def functions(kind: str) -> dict[str, Callable[..., Any]]:
    """Charge les fonctions d'un module explicitement configuré au déploiement."""
    module = getenv("CONCORDIA_FUNCTIONS_MODULE")
    if not module:
        return {}
    registry = getattr(import_module(module), kind)
    if not isinstance(registry, dict):
        raise ValueError(f"{kind} doit être un dictionnaire de fonctions.")
    validated: dict[str, Callable[..., Any]] = {}
    for name, function in cast(dict[object, object], registry).items():
        if not isinstance(name, str) or not name or not callable(function):
            raise ValueError(f"Déclaration invalide dans {kind}.")
        _validate_contract(name, function, rule=kind == "RULES")
        validated[name] = function
    return validated


def invoke(function: Callable[..., Any], *inputs: object, **parameters: Any) -> Any:
    """Valide les arguments selon leurs annotations avant d'appeler la fonction."""
    bound = signature(function).bind(*inputs, **parameters)
    hints = get_type_hints(function, include_extras=True)
    for name, value in bound.arguments.items():
        bound.arguments[name] = TypeAdapter(hints[name]).validate_python(value)
    return TypeAdapter(hints["return"]).validate_python(
        function(*bound.args, **bound.kwargs), strict=True
    )
