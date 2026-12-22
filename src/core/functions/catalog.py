"""Catalogue des opérations et paramètres utilisables par les interfaces."""
from __future__ import annotations

from collections.abc import Callable
from inspect import Parameter, signature
from typing import Any, get_type_hints

from pydantic import BaseModel, TypeAdapter

from functions.rules import MAPPER as RULES
from functions.rules.stringal import SIMILARITY_ALGORITHMS
from functions.transformation import MAPPER as TRANSFORMATIONS, get_class_and_method
from functions.transformation.general import CAST_TYPES
from personalized.registry import functions


class OperationParameter(BaseModel):
    """Paramètre configurable d'une opération."""

    name: str
    required: bool
    schema_: dict[str, Any]


class OperationContract(BaseModel):
    """Contrat d'une opération exposée aux clients."""

    name: str
    personalized: bool = False
    description: str
    parameters: list[OperationParameter]


class OperationCatalog(BaseModel):
    """Opérations de préparation et de comparaison."""

    transformations: list[OperationContract]
    rules: list[OperationContract]


def _describe(
    name: str, function: Callable[..., Any], skip: int, personalized: bool = False,
) -> OperationContract:
    hints = get_type_hints(function, include_extras=True)
    parameters: list[OperationParameter] = []
    for parameter in list(signature(function).parameters.values())[skip:]:
        schema: dict[str, Any]
        if name == "cast" and not personalized and parameter.name == "target_type":
            schema = {"type": "string", "enum": list(CAST_TYPES)}
        elif name == "string_similarity" and not personalized and parameter.name == "algorithm":
            schema = {"type": "string", "enum": list(SIMILARITY_ALGORITHMS)}
        else:
            schema = TypeAdapter(hints[parameter.name]).json_schema()
        if parameter.default is not Parameter.empty:
            schema["default"] = (
                TypeAdapter(hints[parameter.name]).dump_python(parameter.default, mode="json")
                if parameter.default is not None else None
            )
        parameters.append(OperationParameter(
            name=parameter.name, required=parameter.default is Parameter.empty, schema_=schema,
        ))
    return OperationContract(
        name=name, personalized=personalized,
        description=(function.__doc__ or "").strip().split("\n", 1)[0], parameters=parameters,
    )


def catalog() -> OperationCatalog:
    """Expose le catalogue issu des signatures réellement exécutées."""
    transformations: list[OperationContract] = []
    for name in TRANSFORMATIONS:
        cls, method = get_class_and_method(name)
        transformations.append(_describe(name, getattr(cls, method), 1))
    for name, function in functions("TRANSFORMATIONS").items():
        if name in TRANSFORMATIONS:
            raise ValueError(f"Transformation personnalisée déjà enregistrée : {name}.")
        transformations.append(_describe(name, function, 1, True))
    return OperationCatalog(
        transformations=transformations,
        rules=[_describe(name, method, 1) for name, method in RULES.items()] + [
            _describe(name, function, 2, True) for name, function in functions("RULES").items()
        ],
    )
