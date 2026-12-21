"""Exécution des transformations déclarées sur un jeu de données.

.. errorclass::
    - `TransformationError`: Une transformation ou une valeur ne peut pas être traitée.

.. class::
    - `DatasetTransformer`: Applique les transformations d'un modèle à un jeu de données.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, cast

from functions.normalize import Dataset
from functions.transformation import MAPPER, get_class_and_method
from functions.transformation.general import CAST_TYPES, RoundingType
from models.contracts.model import ModelDocument, Operation, Transformation


class TransformationError(ValueError):
    """Une transformation ne peut pas être exécutée."""


class DatasetTransformer:
    """Applique les transformations d'un modèle à un jeu de données.

    .. methods::
        - `transform`: Applique les transformations et renvoie le jeu sérialisable.
        - `audit`: Fournit l'audit des transformations appliquées.
    """

    def __init__(self, dataset: Dataset, document: ModelDocument, side: str) -> None:
        """Prépare le transformateur pour un jeu et un côté du modèle.

        :param dataset: Jeu de données normalisé à transformer.
        :type dataset: Dataset
        :param document: Modèle contenant les transformations déclarées.
        :type document: ModelDocument
        :param side: Côté source dont les transformations doivent être appliquées.
        :type side: str
        """
        self.dataset = dataset
        self.document = document
        self.side = side

    def _parameters(
        self, operation: Operation, values: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Résout les références et types des paramètres d'une opération.

        :param operation: Opération dont les paramètres sont préparés.
        :type operation: Operation
        :param values: Valeurs courantes des champs de la transformation n-aire.
        :type values: dict[str, Any] | None

        :returns: Paramètres prêts à être transmis à la méthode de transformation.
        :rtype: dict[str, Any]

        :raises TransformationError: Si le type cible d'un cast est inconnu.
        """
        parameters = dict(operation.parameters)
        if values is not None:
            parameters = {
                key: values[value] if key not in ("target_type", "rounding")
                and isinstance(value, str) and value in values else value
                for key, value in parameters.items()
            }
        if operation.operation == "cast":
            target = parameters.get("target_type")
            if not isinstance(target, str) or target not in CAST_TYPES:
                raise TransformationError("Type cible de cast inconnu.")
            parameters["target_type"] = CAST_TYPES[target]
            if "rounding" in parameters:
                parameters["rounding"] = RoundingType(parameters["rounding"])
        return parameters

    def _apply(self, operation: Operation, value: Any, parameters: dict[str, Any]) -> Any:
        """Applique une opération à une valeur unique.

        :param operation: Opération à exécuter.
        :type operation: Operation
        :param value: Valeur d'entrée de l'opération.
        :type value: Any
        :param parameters: Paramètres de l'opération déjà résolus.
        :type parameters: dict[str, Any]

        :returns: Résultat de l'opération.
        :rtype: Any

        :raises TransformationError: Si l'opération n'est pas enregistrée.
        """
        try:
            cls, method_name = get_class_and_method(operation.operation)
        except KeyError as error:
            raise TransformationError(f"Opération inconnue : {operation.operation}.") from error
        instance = cast(Callable[[Any], Any], cls)(value)
        return getattr(instance, method_name)(**parameters)

    def _apply_many(
        self, operation: Operation, names: object, values: dict[str, Any]
    ) -> None:
        """Applique une opération à chaque champ référencé d'une transformation n-aire.

        :param operation: Opération à exécuter sur chaque champ.
        :type operation: Operation
        :param names: Noms des champs à transformer.
        :type names: object
        :param values: Valeurs courantes indexées par nom de champ.
        :type values: dict[str, Any]

        :raises TransformationError: Si les noms ne référencent pas les champs disponibles.
        """
        if not isinstance(names, list) or not names or not all(
            isinstance(name, str) and name in values for name in cast(list[object], names)
        ):
            raise TransformationError("Le paramètre values doit référencer les champs inputs.")
        for name in cast(list[str], names):
            values[name] = self._apply(operation, values[name], self._parameters(operation, values))

    def _transform_multiple(self, row: dict[str, Any], transformation: Transformation) -> Any:
        """Exécute la pipeline d'une transformation n-aire sur une ligne.

        :param row: Ligne contenant les champs d'entrée.
        :type row: dict[str, Any]
        :param transformation: Transformation n-aire à appliquer.
        :type transformation: Transformation

        :returns: Valeur finale produite par la pipeline.
        :rtype: Any

        :raises TransformationError: Si les champs référencés ou la sortie sont invalides.
        """
        values = {name: row[name] for name in transformation.inputs or []}
        output: Any = None
        has_output = False
        for operation in transformation.pipeline:
            raw_parameters = dict(operation.parameters)
            names = raw_parameters.pop("values", None)
            single = operation.model_copy(update={"parameters": raw_parameters})
            if names is not None:
                self._apply_many(single, names, values)
                has_output = False
            else:
                name = raw_parameters.pop("value", None)
                if not isinstance(name, str) or name not in values:
                    raise TransformationError(
                        "Le paramètre value doit référencer un champ inputs."
                    )
                single = operation.model_copy(update={"parameters": raw_parameters})
                output = self._apply(single, values[name], self._parameters(single, values))
                has_output = True
        if not has_output:
            raise TransformationError(
                "La transformation n-aire doit produire une valeur finale."
            )
        return output

    def _transform_row(
        self, row: dict[str, Any], transformation: Transformation
    ) -> dict[str, Any]:
        """Applique une transformation à une ligne et renvoie la ligne modifiée.

        :param row: Ligne d'entrée.
        :type row: dict[str, Any]
        :param transformation: Transformation à appliquer.
        :type transformation: Transformation

        :returns: Copie de la ligne avec sa valeur de sortie mise à jour.
        :rtype: dict[str, Any]

        :raises TransformationError: Si les entrées ou la sortie sont invalides.
        """
        result = dict(row)
        if transformation.input is not None:
            value: Any = result[transformation.input]
            for operation in transformation.pipeline:
                value = self._apply(operation, value, self._parameters(operation))
            result[transformation.output or transformation.input] = value
        else:
            if transformation.output is None:
                raise TransformationError(
                    "La transformation n-aire doit définir un champ de sortie."
                )
            result[transformation.output] = self._transform_multiple(result, transformation)
        return result

    def _json_value(self, value: Any) -> str | int | float | bool | None:
        """Convertit une valeur transformée en scalaire sérialisable en JSON.

        :param value: Valeur à convertir.
        :type value: Any

        :returns: Scalaire compatible avec le format JSON.
        :rtype: str | int | float | bool | None

        :raises TransformationError: Si le type ou la valeur numérique n'est pas pris en charge.
        """
        if isinstance(value, Decimal):
            if not value.is_finite():
                raise TransformationError("Un décimal non fini ne peut pas être enregistré.")
            return str(value)
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        if isinstance(value, float) and not math.isfinite(value):
            raise TransformationError("Un nombre non fini ne peut pas être enregistré.")
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        raise TransformationError(
            f"Type de résultat non pris en charge : {type(value).__name__}."
        )

    def transform(self) -> Dataset:
        """Applique, dans l'ordre, les transformations du côté demandé.

        :returns: Copie du jeu transformé, sérialisable en JSON
        :rtype: Dataset
        :raises TransformationError: Si une opération ou une valeur est invalide
        """
        transformations = [
            item for item in self.document.transformations if item.source == self.side
        ]
        for transformation in transformations:
            for operation in transformation.pipeline:
                if operation.operation not in MAPPER:
                    raise TransformationError(f"Opération inconnue : {operation.operation}.")
        rows: list[dict[str, Any]] = [dict(row) for row in self.dataset]
        for index, row in enumerate(rows):
            for transformation in transformations:
                try:
                    row = self._transform_row(row, transformation)
                except (
                    KeyError,
                    TypeError,
                    ValueError,
                    ArithmeticError,
                    AttributeError,
                    re.error
                ) as error:
                    raise TransformationError(
                        f"Transformation {self.side}, ligne {index + 1} : {error}"
                    ) from error
            try:
                rows[index] = {key: self._json_value(value) for key, value in row.items()}
            except TransformationError as error:
                raise TransformationError(
                    f"Transformation {self.side}, ligne {index + 1} : {error}"
                ) from error
        return cast(Dataset, rows)

    def _selected_transformations(self) -> list[Transformation]:
        """Sélectionne les transformations du côté demandé."""
        return [
            item for item in self.document.transformations if item.source == self.side
        ]

    def _validate_operations(self, transformations: list[Transformation]) -> None:
        """Vérifie que toutes les opérations sont enregistrées.

        :param transformations: Liste des transformations à vérifier.
        :type transformations: list[Transformation]

        :raises TransformationError: Si une opération est inconnue.
        """
        for transformation in transformations:
            for operation in transformation.pipeline:
                if operation.operation not in MAPPER:
                    raise TransformationError(
                        f"Opération inconnue : {operation.operation}."
                    )

    def _audit_unary(
        self,
        row: dict[str, Any],
        transformation: Transformation,
        operations: list[dict[str, Any]],
    ) -> None:
        """Trace une transformation appliquée à un seul champ.

        :param row: Ligne d'entrée originale.
        :type row: dict[str, Any]
        :param transformation: Transformation à appliquer.
        :type transformation: Transformation
        :param operations: Liste des opérations appliquées pour audit.
        :type operations: list[dict[str, Any]]

        :raises TransformationError: Si une opération ou une valeur est invalide.
        """
        value = row[transformation.input or ""]
        for operation in transformation.pipeline:
            before = value
            value = self._apply(operation, value, self._parameters(operation))
            operations.append({
                "operation": operation.operation,
                "parameters": operation.parameters,
                "before": before,
                "after": value,
            })
        row[transformation.output or transformation.input or ""] = value

    def _audit_multiple(
        self,
        row: dict[str, Any],
        transformation: Transformation,
        operations: list[dict[str, Any]],
    ) -> None:
        """Trace une transformation appliquée à plusieurs champs.

        :param row: Ligne d'entrée originale.
        :type row: dict[str, Any]
        :param transformation: Transformation à appliquer.
        :type transformation: Transformation
        :param operations: Liste des opérations appliquées pour audit.
        :type operations: list[dict[str, Any]]

        :raises TransformationError: Si une opération ou une valeur est invalide.
        """
        values = {name: row[name] for name in transformation.inputs or []}
        has_output = False
        for operation in transformation.pipeline:
            raw_parameters = dict(operation.parameters)
            names = raw_parameters.pop("values", None)
            single = operation.model_copy(update={"parameters": raw_parameters})
            before = dict(values)
            if names is not None:
                self._apply_many(single, names, values)
            else:
                name = raw_parameters.pop("value", None)
                if not isinstance(name, str) or name not in values:
                    raise TransformationError(
                        "Le paramètre value doit référencer un champ inputs."
                    )
                output = self._apply(
                    single, values[name], self._parameters(single, values)
                )
                if transformation.output is not None:
                    row[transformation.output] = output
                    values[transformation.output] = output
                    has_output = True
            operations.append({
                "operation": operation.operation,
                "parameters": operation.parameters,
                "before": before,
                "after": dict(values),
            })
        if not has_output:
            raise TransformationError(
                "La transformation n-aire doit produire une valeur finale."
            )

    def _audit_row(
        self,
        source_row: dict[str, Any],
        line: int,
        transformations: list[Transformation],
    ) -> dict[str, Any]:
        """Trace toutes les transformations d'une seule ligne.

        :param source_row: Ligne d'entrée originale.
        :type source_row: dict[str, Any]
        :param line: Numéro de la ligne dans le jeu.
        :type line: int
        :param transformations: Liste des transformations à appliquer.
        :type transformations: list[Transformation]

        :returns: Dictionnaire contenant la ligne, les transformations et les valeurs finales.
        :rtype: dict[str, Any]

        :raises TransformationError: Si une opération ou une valeur est invalide.
        """
        row = dict(source_row)
        trace: list[dict[str, Any]] = []
        for transformation in transformations:
            operations: list[dict[str, Any]] = []
            try:
                if transformation.input is not None:
                    self._audit_unary(row, transformation, operations)
                else:
                    self._audit_multiple(row, transformation, operations)
            except (
                KeyError,
                TypeError,
                ValueError,
                ArithmeticError,
                AttributeError,
                re.error,
            ) as error:
                raise TransformationError(
                    f"Transformation {self.side}, ligne {line} : {error}"
                ) from error
            trace.append({
                "input": transformation.input or transformation.inputs,
                "output": transformation.output or transformation.input,
                "operations": operations,
            })

        try:
            output = {key: self._json_value(value) for key, value in row.items()}
            input_row = {
                key: self._json_value(value) for key, value in source_row.items()
            }
        except TransformationError as error:
            raise TransformationError(
                f"Transformation {self.side}, ligne {line} : {error}"
            ) from error
        return {
            "line": line,
            "input": input_row,
            "transformations": trace,
            "output": output,
        }

    def audit(self) -> dict[str, Any]:
        """Trace les transformations appliquées à chaque ligne du jeu.

        :returns: Copie du jeu, les opérations appliquées et les valeurs finales.
        :rtype: dict[str, Any]

        :raises TransformationError: Si une opération ou une valeur est invalide.
        """
        transformations = self._selected_transformations()
        self._validate_operations(transformations)
        rows = [
            self._audit_row(source_row, line, transformations)
            for line, source_row in enumerate(self.dataset, 1)
        ]
        return {
            "side": self.side,
            "rows": rows,
        }
