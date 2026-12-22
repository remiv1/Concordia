"""Contrat et validation structurelle des modèles de réconciliation.

.. class::
    - `Contract`: Configuration commune aux modèles de contrat.
    - `Metadata`: Métadonnées d'un modèle.
    - `ModelInfo`: Identité, version et statut d'un modèle.
    - `SourceField`: Déclaration d'un champ source.
    - `Source`: Déclaration d'une source et de ses champs.
    - `Sources`: Sources gauche et droite du modèle.
    - `Operation`: Opération et paramètres d'une pipeline.
    - `Transformation`: Transformation déclarée d'une source.
    - `Mapping`: Correspondance entre deux champs.
    - `Rule`: Règle appliquée à un mapping.
    - `PolicyRule`: Sélection de règles et logique de décision.
    - `Thresholds`: Seuils de correspondance et d'ambiguïté.
    - `DecisionPolicy`: Règles et seuils de décision.
    - `Grouping`: Formes de groupement, agrégations et politique associée.
    - `ModelStructure`: Structure d'un modèle avant contrôle des références.
    - `ModelDocument`: Document complet avec références validées.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

ModelStatus = Literal["DRAFT", "TEST", "SURVEY", "AUTONOMOUS"]
MODEL_STATUSES: tuple[ModelStatus, ...] = get_args(ModelStatus)
StatusTransitionKind = Literal["same", "minor", "major", "version"]


def validate_status_transition(
    old_status: str,
    new_status: str,
    kind: StatusTransitionKind,
) -> None:
    """Valide une transition de statut lors d'une mise à jour de modèle.

    :param old_status: Statut courant de la version.
    :param new_status: Statut demandé pour la mise à jour.
    :param kind: Nature de la transition de version.
    :raises ValueError: Si la transition de statut est interdite.
    """
    old = MODEL_STATUSES.index(old_status)
    new = MODEL_STATUSES.index(new_status)
    if kind == "version" and new_status != "DRAFT":
        raise ValueError("Une nouvelle VERSION doit commencer en DRAFT.")
    if kind in ("same", "minor") and new < old:
        raise ValueError("Le statut ne peut pas régresser sur cette version.")
    if kind == "major" and new > old:
        raise ValueError("Le statut ne peut pas progresser en version majeure.")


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
    """Informations de base sur un modèle.

    .. methods::
        - `validate_id`: Vérifie que l'identifiant fourni n'est pas vide.
    """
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
    """Transformation appliquée à une source de données.

    .. methods::
        - `validate_inputs`: Vérifie les entrées et la sortie de la transformation.
    """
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
    """Règle de politique définissant la logique de décision.

    .. methods::
        - `validate_rule_selection`: Vérifie la sélection et la combinaison des règles.
    """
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
    """Seuils de décision pour la correspondance des données.

    .. methods::
        - `validate_order`: Vérifie l'ordre des seuils de décision.
    """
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


GroupShape = Literal["1-N", "N-1", "N-M"]
type GroupReferenceError = tuple[tuple[str | int, ...], str]


class Grouping(Contract):
    """Formes, agrégations et politique des candidats groupés.

    .. methods::
        - `validate_grouping`: Vérifie les formes, limites et règles du groupement.
        - `reference_errors`: Identifie les références de groupement invalides.
    """

    shapes: list[GroupShape] = Field(min_length=1, max_length=3)
    max_left_size: int = Field(ge=1)
    max_right_size: int = Field(ge=1)
    left: dict[str, Literal["sum"]] = Field(default_factory=dict)
    right: dict[str, Literal["sum"]] = Field(default_factory=dict)
    decision_policy: DecisionPolicy

    @model_validator(mode="after")
    def validate_grouping(self) -> Grouping:
        """Vérifie que les limites et la politique permettent les formes choisies."""
        if len(set(self.shapes)) != len(self.shapes):
            raise ValueError("Formes de regroupement dupliquées.")
        if (
            (self.groups_left and self.max_left_size < 2)
            or (self.groups_right and self.max_right_size < 2)
        ):
            raise ValueError("La taille maximale d'un côté regroupé doit être au moins 2.")
        if not self.decision_policy.rules or self.decision_policy.thresholds is None:
            raise ValueError("Le regroupement exige des règles et des seuils de décision.")
        return self

    @property
    def groups_left(self) -> bool:
        """Indique si la source gauche peut contenir plusieurs lignes par candidat."""
        return "N-1" in self.shapes or "N-M" in self.shapes

    @property
    def groups_right(self) -> bool:
        """Indique si la source droite peut contenir plusieurs lignes par candidat."""
        return "1-N" in self.shapes or "N-M" in self.shapes

    def reference_errors(
        self, fields: dict[str, set[str]], mappings: list[Mapping], rules: list[Rule]
    ) -> list[GroupReferenceError]:
        """Liste les références de groupe invalides, avec leur emplacement."""
        errors, used_mappings = self._policy_mapping_ids(rules)
        by_mapping = {mapping.id: mapping for mapping in mappings}
        used = [by_mapping[name] for name in sorted(used_mappings & by_mapping.keys())]
        errors.extend(self._aggregation_errors("left", fields, used))
        errors.extend(self._aggregation_errors("right", fields, used))
        return errors

    def _policy_mapping_ids(self, rules: list[Rule]) -> tuple[list[GroupReferenceError], set[str]]:
        """Récupère les mappings référencés par les règles de la politique.

        :param rules: Règles déclarées dans le modèle.
        :type rules: list[Rule]
        :returns: Diagnostics de référence et identifiants de mapping utilisés.
        :rtype: tuple[list[GroupReferenceError], set[str]]
        """
        errors: list[GroupReferenceError] = []
        by_rule = {rule.id: rule for rule in rules}
        used_mappings: set[str] = set()
        for index, policy_rule in enumerate(self.decision_policy.rules):
            names = [policy_rule.rule] if policy_rule.rule is not None else policy_rule.rules or []
            for name in names:
                rule = by_rule.get(name)
                if rule is None:
                    errors.append((
                        ("decision_policy", "rules", index), f"Règle inconnue : {name}."
                    ))
                else:
                    used_mappings.add(rule.mapping)
        return errors, used_mappings

    def _aggregation_errors(
        self, side: Literal["left", "right"], fields: dict[str, set[str]], mappings: list[Mapping]
    ) -> list[GroupReferenceError]:
        """Vérifie les champs agrégés et requis pour un côté du groupement.

        :param side: Côté source à vérifier.
        :type side: Literal["left", "right"]
        :param fields: Champs déclarés pour chaque source.
        :type fields: dict[str, set[str]]
        :param mappings: Mappings utilisés par les règles du groupement.
        :type mappings: list[Mapping]
        :returns: Erreurs de référence d'agrégation pour ce côté.
        :rtype: list[GroupReferenceError]
        """
        aggregations = self.left if side == "left" else self.right
        required = self.groups_left if side == "left" else self.groups_right
        errors: list[GroupReferenceError] = []
        if fields:
            for name in sorted(aggregations.keys() - fields[side]):
                errors.append(((side, name), f"Champ inconnu : {name}."))
        if required:
            for mapping in mappings:
                name = mapping.left if side == "left" else mapping.right
                if name not in aggregations:
                    errors.append(((side, name), f"Agrégation requise pour {name}."))
        return errors


class ModelStructure(Contract):
    """Structure d'un modèle avant vérification des références."""
    model: ModelInfo
    sources: Sources
    transformations: list[Transformation]
    mapping: list[Mapping]
    rules: list[Rule]
    decision_policy: DecisionPolicy
    grouping: Annotated[Grouping | None, Field(exclude_if=lambda value: value is None)] = None
    test_report: list[Any] | dict[str, Any]


class ModelDocument(ModelStructure):
    """Document complet avec vérification des références.

    .. methods::
        - `validate_references`: Vérifie les références entre les sections du modèle.
    """

    @model_validator(mode="after")
    def validate_references(self) -> ModelDocument:
        """Vérifie les identifiants et les références entre les sections."""
        fields = self._source_fields()
        self._validate_transformations(fields)
        mapping_ids = self._validate_mappings(fields)
        self._validate_rules(mapping_ids)
        if self.grouping is not None:
            errors = self.grouping.reference_errors(fields, self.mapping, self.rules)
            if errors:
                raise ValueError(errors[0][1])
        return self

    def _source_fields(self) -> dict[str, set[str]]:
        """Construit l'index des champs déclarés pour les deux sources.

        :returns: Noms des champs indexés par côté.
        :rtype: dict[str, set[str]]
        :raises ValueError: Si une source déclare plusieurs fois le même champ.
        """
        fields: dict[str, set[str]] = {}
        for side in ("left", "right"):
            names = [field.name for field in getattr(self.sources, side).fields]
            if len(names) != len(set(names)):
                raise ValueError(f"Champs dupliqués dans la source {side}.")
            fields[side] = set(names)
        return fields

    def _validate_transformations(self, fields: dict[str, set[str]]) -> None:
        """Vérifie les champs d'entrée et ajoute les sorties des transformations.

        :param fields: Champs connus pour chaque source, modifiés en place.
        :type fields: dict[str, set[str]]
        :raises ValueError: Si une transformation référence un champ inconnu.
        """
        for transformation in self.transformations:
            inputs = [transformation.input] \
                if transformation.input is not None \
                else transformation.inputs or []
            if not set(inputs).issubset(fields[transformation.source]):
                raise ValueError(f"Champ inconnu dans la transformation {transformation.source}.")
            if transformation.output is not None:
                fields[transformation.source].add(transformation.output)

    def _validate_mappings(self, fields: dict[str, set[str]]) -> set[str]:
        """Valide les identifiants et les champs des mappings.

        :param fields: Champs connus pour chaque source.
        :type fields: dict[str, set[str]]
        :returns: Identifiants de mapping déclarés.
        :rtype: set[str]
        :raises ValueError: Si un identifiant, une paire ou un champ est invalide.
        """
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
        """Vérifie les identifiants, mappings et références des règles.

        :param mapping_ids: Identifiants de mapping valides.
        :type mapping_ids: set[str]
        :raises ValueError: Si une règle est dupliquée ou référence une donnée inconnue.
        """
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
