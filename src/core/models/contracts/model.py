"""Contrat et validation structurelle des modèles de réconciliation."""
from __future__ import annotations

from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

ModelStatus = Literal["DRAFT", "TEST", "SURVEY", "AUTONOMOUS"]
MODEL_STATUSES: tuple[ModelStatus, ...] = get_args(ModelStatus)


class Contract(BaseModel):
    """Classe de base pour tous les contrats de modèles."""
    model_config = ConfigDict(extra="forbid", strict=True)


class Metadata(Contract):
    """Métadonnées associées à un modèle."""
    manager: str
    author: str
    created_at: str
    updated_at: str


class ModelInfo(Contract):
    """Informations de base sur un modèle."""
    id: str | None = None
    name: str = Field(min_length=1)
    description: str
    version: str = Field(pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
    status: ModelStatus
    archived: bool
    metadata: Metadata

    @model_validator(mode="after")
    def validate_id(self) -> ModelInfo:
        """Rejette un identifiant vide lorsqu'il est fourni."""
        if self.id is not None and not self.id.strip():
            raise ValueError("L'identifiant du modèle ne peut pas être vide.")
        return self


class SourceField(Contract):
    """Champ d'une source de données."""
    name: str = Field(min_length=1)
    type: Literal["string", "date", "float", "boolean", "integer"]


class Source(Contract):
    """Source de données avec ses champs."""
    name: str = Field(min_length=1)
    description: str
    fields: list[SourceField]


class Sources(Contract):
    """Regroupe les sources de données gauche et droite."""
    left: Source
    right: Source


class Operation(Contract):
    """Opération de transformation avec ses paramètres."""
    operation: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)


class Transformation(Contract):
    """Transformation appliquée à une source de données."""
    source: Literal["left", "right"]
    input: str | None = None
    inputs: list[str] | None = None
    output: str | None = None
    pipeline: list[Operation] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_inputs(self) -> Transformation:
        """Vérifie la forme unaire ou n-aire d'une transformation."""
        if (self.input is None) == (self.inputs is None):
            raise ValueError("Une transformation exige input ou inputs, mais pas les deux.")
        if self.input is not None and not self.input:
            raise ValueError("Le champ input ne peut pas être vide.")
        if self.inputs is not None and (not self.inputs or not all(self.inputs) or not self.output):
            raise ValueError("Une transformation n-aire exige inputs et output non vides.")
        if self.output is not None and not self.output:
            raise ValueError("Le champ output ne peut pas être vide.")
        return self


class Mapping(Contract):
    """Correspondance entre les champs gauche et droite."""
    id: str = Field(min_length=1)
    left: str = Field(min_length=1)
    right: str = Field(min_length=1)


class Rule(Contract):
    """Règle appliquée à une correspondance."""
    id: str = Field(min_length=1)
    mapping: str = Field(min_length=1)
    operation: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    personalized: bool = False


class PolicyRule(Contract):
    """Règle de politique définissant la logique de décision."""
    rule: str | None = None
    rules: list[str] | None = None
    logic: Literal["and", "or", "xor"] | None = None
    weight: int | float
    stop: bool = False

    @model_validator(mode="after")
    def validate_rule_selection(self) -> PolicyRule:
        """Vérifie la sélection des règles et leur combinaison."""
        if (self.rule is None) == (self.rules is None):
            raise ValueError("Une décision exige rule ou rules, mais pas les deux.")
        if self.rule is not None and (not self.rule or self.logic is not None):
            raise ValueError("Une règle simple ne peut pas spécifier logic.")
        if self.rules is not None and (not self.rules or not all(self.rules) or self.logic is None):
            raise ValueError("Une combinaison exige rules et logic.")
        return self


class Thresholds(Contract):
    """Seuils de décision pour la correspondance des données."""
    match: int | float
    ambiguous: int | float

    @model_validator(mode="after")
    def validate_order(self) -> Thresholds:
        """Vérifie l'ordre des seuils de décision."""
        if self.ambiguous > self.match:
            raise ValueError("Le seuil ambiguous ne peut pas dépasser match.")
        return self


class DecisionPolicy(Contract):
    """Politique de décision définissant les règles et les seuils."""
    rules: list[PolicyRule] = Field(default_factory=list[PolicyRule])
    thresholds: Thresholds | None = None


class ModelStructure(Contract):
    """Structure d'un modèle avant vérification des références."""
    model: ModelInfo
    sources: Sources
    transformations: list[Transformation]
    mapping: list[Mapping]
    rules: list[Rule]
    decision_policy: DecisionPolicy
    test_report: list[Any] | dict[str, Any]


class ModelDocument(ModelStructure):
    """Document complet avec vérification des références."""

    @model_validator(mode="after")
    def validate_references(self) -> ModelDocument:
        """Vérifie les identifiants et les références entre les sections."""
        fields = self._source_fields()
        self._validate_transformations(fields)
        mapping_ids = self._validate_mappings(fields)
        self._validate_rules(mapping_ids)
        return self

    def _source_fields(self) -> dict[str, set[str]]:
        fields: dict[str, set[str]] = {}
        for side in ("left", "right"):
            names = [field.name for field in getattr(self.sources, side).fields]
            if len(names) != len(set(names)):
                raise ValueError(f"Champs dupliqués dans la source {side}.")
            fields[side] = set(names)
        return fields

    def _validate_transformations(self, fields: dict[str, set[str]]) -> None:
        for transformation in self.transformations:
            inputs = [transformation.input] \
                if transformation.input is not None \
                else transformation.inputs or []
            if not set(inputs).issubset(fields[transformation.source]):
                raise ValueError(f"Champ inconnu dans la transformation {transformation.source}.")
            if transformation.output is not None:
                fields[transformation.source].add(transformation.output)

    def _validate_mappings(self, fields: dict[str, set[str]]) -> set[str]:
        mapping_ids: set[str] = set()
        pairs: set[tuple[str, str]] = set()
        for mapping in self.mapping:
            pair = (mapping.left, mapping.right)
            if mapping.id in mapping_ids or pair in pairs:
                raise ValueError("Identifiant ou paire de mapping dupliqué.")
            if mapping.left not in fields["left"] or mapping.right not in fields["right"]:
                raise ValueError(f"Champ inconnu dans le mapping {mapping.id}.")
            mapping_ids.add(mapping.id)
            pairs.add(pair)
        return mapping_ids

    def _validate_rules(self, mapping_ids: set[str]) -> None:
        rule_ids: set[str] = set()
        for rule in self.rules:
            if rule.id in rule_ids or rule.mapping not in mapping_ids:
                raise ValueError(f"Règle dupliquée ou mapping inconnu : {rule.id}.")
            rule_ids.add(rule.id)
        for policy_rule in self.decision_policy.rules:
            references = [policy_rule.rule] \
                if policy_rule.rule is not None \
                else policy_rule.rules or []
            if not set(references).issubset(rule_ids):
                raise ValueError("La politique de décision référence une règle inconnue.")
