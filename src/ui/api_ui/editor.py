"""Construction et lecture des formulaires de modèles."""
from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Any, Protocol, cast


type Schema = dict[str, Any]


class Form(Protocol):
    """Valeurs textuelles reçues depuis le formulaire."""

    def __getitem__(self, key: str) -> str: ...
    def get(self, key: str, fallback: str, /) -> str:
        """Lit le champ ou renvoie la valeur de repli."""
        ...
    def getlist(self, key: str) -> list[str]:
        """Lit toutes les valeurs d'un champ répété."""
        ...


@dataclass(frozen=True, slots=True)
class Step:
    """Étape de l'assistant et sections du modèle qu'elle modifie."""

    key: str
    title: str
    summary: str
    sections: tuple[str, ...]


STEPS = (
    Step(
        "model",
        "Identité",
        "Nommez le modèle et désignez son auteur et son responsable.",
        ("model",),
    ),
    Step(
        "files",
        "Fichiers",
        "Chargez un fichier d'exemple de chaque côté. Le navigateur analyse "
        "les fichiers ; seuls les échantillons demandés pour l'IA sont transmis.",
        ("sources",)),
    Step(
        "columns",
        "Colonnes",
        "Cochez les colonnes utiles et vérifiez le type proposé.",
        (),
    ),
    Step(
        "transformations",
        "Préparation",
        "Nettoyez ou convertissez les valeurs avant de les "
        "comparer. Cette étape est facultative.",
        ("transformations",)),
    Step(
        "mapping",
        "Correspondances",
        "Associez les colonnes de gauche et de droite qui "
        "décrivent la même information.",
        ("mapping",)),
    Step(
        "rules",
        "Règles",
        "Choisissez comment comparer chaque correspondance.",
        ("rules",)),
    Step(
        "decision",
        "Décision",
        "Attribuez des points aux règles et fixez les seuils de "
        "décision.",
        ("decision_policy", "grouping")),
    Step(
        "report",
        "Rapport de test",
        "Choisissez les indicateurs présentés pendant la phase "
        "de test.",
        ("test_report",)),
)
SIDES = ("left", "right")
FIELD_TYPES = ("string", "date", "float", "boolean", "integer")
METRICS = {
    "decision_distribution": "Répartition des décisions",
    "deterministic_coverage": "Part décidée par une règle bloquante",
    "rule_usage": "Utilisation de chaque règle",
    "score_distribution": "Répartition des scores",
}


DEFINITIONS = "$defs"
LABELS = {
    "model": "Identité du modèle", "name": "Nom", "description": "Description",
    "version": "Version",
    "status": "Maturité", "archived": "Archiver cette version", "metadata": "Auteurs",
    "manager": "Responsable", "author": "Auteur", "created_at": "Date de création",
    "updated_at": "Date de modification", "sources": "Sources de données", "left": "Gauche",
    "right": "Droite", "fields": "Colonnes", "type": "Type de donnée", "input": "Colonne d'entrée",
    "inputs": "Colonnes d'entrée", "output": "Colonne de sortie", "source": "Source",
    "transformations": "Transformations", "pipeline": "Étapes de transformation",
    "operation": "Opération", "parameters": "Réglages", "mapping": "Colonnes à comparer",
    "rules": "Règles", "decision_policy": "Décider du rapprochement", "thresholds": "Seuils",
    "match": "Concordance", "ambiguous": "Ambiguïté", "rule": "Règle", "logic": "Combiner avec",
    "weight": "Points", "stop": "Arrêter si la règle réussit", "grouping": "Rapprochements groupés",
    "shapes": "Formes de groupe", "max_left_size": "Taille maximale à gauche",
    "max_right_size": "Taille maximale à droite", "test_report": "Rapport de test",
    "enabled": "Produire le rapport pendant la phase de test", "metrics": "Indicateurs",
    "id": "Nom court", "target_type": "Convertir en", "format_": "Format de date",
    "rounding": "Arrondi", "precision": "Précision", "scale": "Décimales",
    "equal_allowed": "Accepter aussi l'égalité", "threshold": "Seuil",
    "personalized": "Personnalisée",
    "value": "Colonne à traiter", "values": "Colonnes à traiter", "type_": "Type de tolérance",
    "increment": "Valeur à ajouter", "decrement": "Valeur à soustraire", "factor": "Facteur",
    "divisor": "Diviseur", "min_value": "Minimum", "max_value": "Maximum",
    "years": "Années", "months": "Mois", "days": "Jours", "hours": "Heures",
    "minutes": "Minutes", "seconds": "Secondes", "old": "Texte à remplacer", "new": "Remplacement",
    "default": "Valeur par défaut", "other": "Autre valeur",
    "regex_expression": "Motif de recherche", "regex_flags": "Options du motif", "pattern": "Motif",
    "replacement": "Remplacement", "prefix": "Préfixe", "suffix": "Suffixe",
    "start": "Position de début", "end": "Position de fin", "format_str": "Format de date",
}

COMPARISONS = {
    "==": "Est égal à", "!=": "Est différent de", "<": "Est inférieur à",
    "<=": "Est inférieur ou égal à", ">": "Est supérieur à", ">=": "Est supérieur ou égal à",
    "is": "Est vide", "is not": "N’est pas vide",
}

CHOICES = {
    "string": "Texte", "str": "Texte court", "integer": "Entier", "int": "Entier",
    "float": "Nombre décimal", "decimal": "Décimal de précision fixe", "date": "Date",
    "datetime": "Date et heure", "bool": "Vrai ou faux", "boolean": "Vrai ou faux",
    "left": "Gauche", "right": "Droite", "DRAFT": "Brouillon", "TEST": "En test",
    "SURVEY": "Sous surveillance", "AUTONOMOUS": "Autonome", "and": "Toutes",
    "or": "Au moins une", "xor": "Une seule (ou exclusif)", "ABSOLUTE": "Absolue",
    "RELATIVE": "Relative", "1-N": "Une ligne à gauche, plusieurs à droite",
    "N-1": "Plusieurs à gauche, une à droite", "N-M": "Plusieurs lignes de chaque côté",
    "number": "Nombre décimal", "object": "Champs nommés", "array": "Liste",
    "truncate": "Tronquer", "ceiling": "Arrondir vers le haut", "floor": "Arrondir vers le bas",
    "levenshtein": "Levenshtein", "jaro_winkler": "Jaro-Winkler",
    "token_set_ratio": "Token Set Ratio",
}


def field(kind: str = "string", **values: Any) -> Schema:
    """Déclare un champ de formulaire."""
    return {"type": kind, **values}


def obj(**properties: Schema) -> Schema:
    """Déclare une section de formulaire."""
    return field("object", properties=properties)


def array(item: Schema, **values: Any) -> Schema:
    """Déclare une liste éditable."""
    return field("array", items=item, **values)


def choice(values: list[str], **attributes: Any) -> Schema:
    """Déclare un choix fermé."""
    return field(enum=values, **attributes)


def new_model() -> dict[str, Any]:
    """Prépare un brouillon sans identifiants techniques à saisir."""
    today = date.today().isoformat()
    return {
        "model": {"id": None, "name": "", "description": "", "version": "1.0.0", "status": "DRAFT",
                  "archived": False, "metadata": {"manager": "", "author": "",
                  "created_at": today, "updated_at": today}},
        "sources": {side: {"name": label, "description": "", "fields": []}
                    for side, label in (("left", "Source gauche"), ("right", "Source droite"))},
        "transformations": [], "mapping": [], "rules": [], "decision_policy": {"rules": []},
        "test_report": {"enabled": True, "metrics": list(METRICS)},
    }


def policy(rules: list[str]) -> Schema:
    """Déclare les seuils et les décisions ordonnées."""
    return obj(
        thresholds=obj(match=field("number", default=100), ambiguous=field("number", default=70)),
        rules=array(obj(
            rule=choice(rules, optional=True), rules=array(choice(rules), optional=True),
            logic=choice(["and", "or", "xor"], optional=True), weight=field("number"),
            stop=field("boolean"),
        ), title="Étapes de décision", item_label="Étape", add_label="Ajouter une étape"),
    )


def _available(doc: dict[str, Any], before: int | None = None) -> dict[str, list[str]]:
    fields = {side: [item["name"] for item in source["fields"] if item.get("name")]
              for side, source in doc["sources"].items()}
    for transform in doc["transformations"][:before]:
        if transform.get("output") and transform.get("source") in fields:
            names = fields[transform["source"]]
            if transform["output"] not in names:
                names.append(transform["output"])
    return fields


def _operation(item: dict[str, Any], catalog_items: list[dict[str, Any]], *,
               inputs: list[str] | None = None, rule: bool = False) -> dict[str, Schema]:
    selection = {
        (f"custom:{op['name']}" if op["personalized"] and rule else op["name"]): op
        for op in catalog_items
    }
    key = item.get("operation", "")
    if rule and item.get("personalized"):
        key = f"custom:{key}"
    selected = selection.get(key, {})
    parameters = {}
    if inputs:
        parameters = {"value": choice(inputs, optional=True),
                      "values": array(choice(inputs), optional=True)}
    for param in selected.get("parameters", []):
        schema = {**param["schema_"], "optional": not param["required"]}
        if key == "null_if" and param["name"] == "test":
            schema = {
                **obj(comparison=choice(list(COMPARISONS), labels=COMPARISONS,
                                        title="Quand la valeur…"),
                      operand={"anyOf": [field(), field("number"), field("boolean")],
                               "title": "Valeur à comparer"}),
                "comparison": True,
            }
        elif inputs and param["name"] not in ("target_type", "rounding"):
            schema = {"anyOf": [*(options(schema) or [schema]),
                                choice(inputs, title="Colonne de la source")],
                      "optional": schema["optional"], DEFINITIONS: schema.get(DEFINITIONS, {})}
        parameters[param["name"]] = schema
    return {
        "operation": choice(list(selection), refresh=True, current=key, labels={
            name: op["description"] or name for name, op in selection.items()
        }),
        "parameters": obj(**parameters),
    }


def _transformations(doc: dict[str, Any], catalog: dict[str, Any]) -> Schema:
    entries: list[Schema] = []
    for index, item in enumerate(doc["transformations"]):
        previous = _available(doc, index).get(item.get("source", "left"), [])
        entries.append(obj(
            source=choice(["left", "right"], refresh=True),
            input=choice(previous, optional=True), inputs=array(choice(previous), optional=True),
            output=field(optional=True),
            pipeline=array(obj(operation=choice(
                [op["name"] for op in catalog["transformations"]], refresh=True
            )), entries=[obj(**_operation(op, catalog["transformations"],
                                         inputs=item.get("inputs")))
                         for op in item.get("pipeline", [])],
                item_label="Étape", add_label="Ajouter une étape"),
        ))
    return array(obj(source=choice(["left", "right"]), pipeline=array(obj())), entries=entries,
                  item_label="Transformation", add_label="Ajouter une transformation")


def _rules(doc: dict[str, Any], catalog: dict[str, Any]) -> Schema:
    mappings = [item["id"] for item in doc["mapping"] if item.get("id")]
    return array(obj(id=field(title="Nom de la règle"), mapping=choice(mappings),
                     operation=field(), parameters=obj()),
                 entries=[obj(id=field(title="Nom de la règle"), mapping=choice(mappings),
                              **_operation(rule, catalog["rules"], rule=True))
                          for rule in doc["rules"]],
                 item_label="Règle", add_label="Ajouter une règle")


def _grouping(doc: dict[str, Any]) -> Schema:
    columns = _available(doc)
    rules = [item["id"] for item in doc["rules"] if item.get("id")]
    return {**obj(
        shapes=array(choice(["1-N", "N-1", "N-M"])),
        max_left_size=field("integer", default=1), max_right_size=field("integer", default=1),
        left=array(choice(columns["left"]), aggregation=True),
        right=array(choice(columns["right"]), aggregation=True), decision_policy=policy(rules),
    ), "optional": True}


def report_is_editable(report: Any) -> bool:
    """Indique si le rapport de test suit la forme proposée par l'assistant."""
    if isinstance(report, list):
        return not report
    return isinstance(report, dict) and set(cast(dict[str, Any], report)) <= {"enabled", "metrics"}


def _report(doc: dict[str, Any]) -> Schema:
    if not report_is_editable(doc["test_report"]):
        return field("preserved")
    return obj(enabled=field("boolean", default=True),
               metrics=array(choice(list(METRICS)), checkboxes=True, labels=METRICS))


def schema_for(doc: dict[str, Any], catalog: dict[str, Any], editing: bool,
               step: int = 0) -> Schema:
    """Construit les sections de l'étape à partir du brouillon et du catalogue."""
    columns = _available(doc)
    builders: dict[str, Callable[[], Schema]] = {
        "model": lambda: obj(
            name=field(), description=field(multiline=True),
            **({"version": field(), "status": choice(["DRAFT", "TEST", "SURVEY", "AUTONOMOUS"]),
                "archived": field("boolean")} if editing else {}),
            metadata=obj(author=field(), manager=field()),
        ),
        "sources": lambda: obj(**{side: obj(name=field(), description=field(multiline=True))
                                  for side in SIDES}),
        "transformations": lambda: _transformations(doc, catalog),
        "mapping": lambda: array(obj(id=field(title="Nom de la correspondance"),
                                     left=choice(columns["left"]),
                                     right=choice(columns["right"])),
                                 item_label="Correspondance",
                                 add_label="Ajouter une correspondance"),
        "rules": lambda: _rules(doc, catalog),
        "decision_policy": lambda: policy([item["id"] for item in doc["rules"] if item.get("id")]),
        "grouping": lambda: _grouping(doc),
        "test_report": lambda: _report(doc),
    }
    return obj(**{key: builders[key]() for key in STEPS[step].sections})


def step_for(location: list[str]) -> int | None:
    """Retrouve l'étape qui contient l'emplacement d'une erreur du Core."""
    if not location:
        return None
    if location[0] == "sources":
        return 2 if "fields" in location else 1
    return next((index for index, step in enumerate(STEPS) if location[0] in step.sections),
                None)


def step_counts(doc: dict[str, Any]) -> list[str]:
    """Résume le contenu déjà saisi pour chaque étape."""
    def plural(count: int, word: str) -> str:
        if not count:
            return ""
        return f"{count} {word}{'s' if count > 1 else ''}"

    fields = sum(len(doc["sources"][side]["fields"]) for side in SIDES)
    return [
        doc["model"].get("name", ""), "", plural(fields, "colonne"),
        plural(len(doc["transformations"]), "transformation"),
        plural(len(doc["mapping"]), "correspondance"), plural(len(doc["rules"]), "règle"),
        plural(len(doc["decision_policy"].get("rules", [])), "étape"), "",
    ]


def read_columns(doc: dict[str, Any], form: Form) -> None:
    """Remplace les colonnes des sources par la sélection faite dans le navigateur."""
    for side in SIDES:
        selected: list[dict[str, str]] = []
        names = [(name, form.get(f"type:{side}:{name}", "string"))
                 for name in form.getlist(f"use:{side}")]
        names.append((form.get(f"new:{side}", ""), form.get(f"newtype:{side}", "string")))
        for name, kind in names:
            name = name.strip()
            if name and all(item["name"] != name for item in selected):
                selected.append({"name": name, "type": kind if kind in FIELD_TYPES else "string"})
        doc["sources"][side]["fields"] = selected


def options(schema: Schema) -> list[Schema]:
    """Retourne les variantes non nulles proposées par un contrat."""
    return [item for item in schema.get("anyOf", schema.get("oneOf", []))
            if item.get("type") != "null"]


def resolve(schema: Schema, root: Schema | None = None) -> Schema:
    """Résout une référence locale du schéma de paramètre."""
    root = root if root is not None else schema
    if "$ref" in schema:
        schema = {**root[DEFINITIONS][schema["$ref"].rsplit("/", 1)[-1]], **schema}
    if schema.get("type") == "object" and isinstance(schema.get("additionalProperties"), dict):
        return {**array(obj(key=field(title="Nom"), value=schema["additionalProperties"])),
                **{key: schema[key] for key in ("optional", "default", "title") if key in schema},
                "dictionary": True, "_root": root}
    return {**schema, "_root": root}


def variant(schema: Schema, value: Any) -> int:
    """Sélectionne la variante correspondant à une valeur existante."""
    for index, item in enumerate(options(schema)):
        if value in item.get("enum", []) or (
            "const" in item and value == item["const"]
        ):
            return index
    kinds: dict[type[object], str] = {
        str: "string", int: "integer", float: "number", bool: "boolean",
        list: "array", dict: "object",
    }
    kind = kinds.get(type(cast(object, value)))
    for index, item in enumerate(options(schema)):
        if item.get("type") == kind and "enum" not in item and "const" not in item:
            return index
    return 0


def default(schema: Schema) -> Any:
    """Initialise un champ ajouté depuis le formulaire."""
    for key in ("default", "const"):
        if key in schema:
            return schema[key]
    if schema.get("enum"):
        return schema["enum"][0]
    alternatives = options(schema)
    if alternatives:
        return default(resolve(alternatives[0], schema.get("_root", schema)))
    match schema.get("type"):
        case "array":
            return {} if schema.get("dictionary") else []
        case "object" | "boolean" as kind:
            return {} if kind == "object" else False
        case _:
            return ""


def _object(value: Any) -> dict[str, Any]:
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return cast(list[Any], value)
    if isinstance(value, dict):
        return list(_object(value))
    return []


def _condition(value: Any) -> dict[str, Any]:
    if not isinstance(value, str) or not value:
        return {"comparison": "==", "operand": ""}
    for operator in sorted(COMPARISONS, key=len, reverse=True):
        prefix = operator + " "
        if value.startswith(prefix):
            try:
                operand: object = ast.literal_eval(value[len(prefix):])
            except (SyntaxError, ValueError):
                break
            if isinstance(operand, (str, bool, int, float)) or operand is None:
                return {"comparison": operator, "operand": operand}
    return {"original": value}


def _object_children(schema: Schema, value: Any, path: str) -> list[tuple[str, dict[str, Any]]]:
    existing = _object(value)
    root = schema["_root"] if DEFINITIONS in schema["_root"] else None
    return [
        (child.get("title", LABELS.get(key, key)), tree(
            child, child.get("current", existing.get(
                key, None if child.get("optional") else default(child)
            )),
            f"{path}/{key}", root,
        ))
        for key, child in schema.get("properties", {}).items()
    ]


def tree(schema: Schema, value: Any, path: str = "", root: Schema | None = None) -> dict[str, Any]:
    """Prépare un arbre de champs pour le rendu HTML."""
    schema = resolve(schema, root)
    if schema.get("comparison"):
        value = _condition(value)
        if "original" in value:
            return {"schema": field("preserved"), "value": value["original"], "path": path,
                    "children": [], "optional": False, "alternatives": [], "index": 0}
    alternatives = options(schema)
    index = variant(schema, value)
    node = {"schema": schema, "value": value, "path": path, "children": [],
            "optional": schema.get("optional", False), "alternatives": alternatives, "index": index}
    if value is None and node["optional"]:
        return node
    if alternatives:
        node["branch"] = tree(alternatives[index], value, f"{path}/~value", schema["_root"])
    elif schema.get("type") == "object":
        node["children"] = _object_children(schema, value, path)
    elif schema.get("type") == "array" and not schema.get("checkboxes"):
        values = (
            [{"key": key, "value": item} for key, item in _object(value).items()]
            if schema.get("dictionary") else _list(value)
        )
        entries = schema.get("entries", [])
        label = schema.get("item_label", "Élément")
        node["children"] = [
            (f"{label} {i + 1}", tree(entries[i] if i < len(entries) else schema["items"],
                                      item, f"{path}/{i}", schema["_root"]))
            for i, item in enumerate(values)
        ]
    return node


def _scalar(schema: Schema, text: str) -> Any:
    if "const" in schema:
        return schema["const"]
    for value in schema.get("enum", []):
        if str(value) == text:
            return value
    kind = schema.get("type")
    if kind == "boolean":
        return text == "true"
    if kind == "integer":
        return int(text)
    if kind == "number":
        number = float(text)
        if not isfinite(number):
            raise ValueError("Nombre non fini.")
        return number
    return text


def _refresh_operation(path: str, original: dict[str, Any], result: dict[str, Any]) -> None:
    if path.startswith("/rules/") and path.count("/") == 2:
        operation: str = result["operation"]
        result["personalized"] = operation.startswith("custom:")
        result["operation"] = operation.removeprefix("custom:")
        if (result["operation"], result["personalized"]) != (
            original.get("operation"), original.get("personalized", False)
        ):
            result["parameters"] = {}
    elif (
        "/pipeline/" in path and path.count("/") == 4
        and result.get("operation") != original.get("operation")
    ):
        result["parameters"] = {}


def _read_object(node: dict[str, Any], form: Form, action: str) -> dict[str, Any] | str:
    original = _object(node["value"])
    result = original.copy()
    for _, child in node["children"]:
        key = child["path"].rsplit("/", 1)[-1]
        item = read(child, form, action)
        if item is None and child["optional"]:
            result.pop(key, None)
        else:
            result[key] = item
    if node["schema"].get("comparison"):
        comparison = result.get("comparison")
        if comparison not in COMPARISONS:
            return ""
        operand = None if comparison in ("is", "is not") else result.get("operand")
        return f"{comparison} {operand!r}"
    _refresh_operation(node["path"], original, result)
    return result


def _read_array(node: dict[str, Any], form: Form, action: str) -> list[Any] | dict[str, Any]:
    schema, path = node["schema"], node["path"]
    if schema.get("checkboxes"):
        chosen = form.getlist(path)
        return [item for item in schema["items"]["enum"] if item in chosen]
    items = [read(child, form, action) for _, child in node["children"]
             if action != f"remove:{child['path']}"]
    if action == f"add:{path}":
        items.append(default(resolve(schema["items"], schema["_root"])))
    for index in range(1, len(items)):
        if action == f"up:{path}/{index}":
            items[index - 1], items[index] = items[index], items[index - 1]
    for index in range(len(items) - 1):
        if action == f"down:{path}/{index}":
            items[index], items[index + 1] = items[index + 1], items[index]
    if schema.get("aggregation"):
        return {item: "sum" for item in items if item}
    if schema.get("dictionary"):
        return {item.get("key", ""): item.get("value") for item in items}
    return items


def _read_value(node: dict[str, Any], form: Form, action: str) -> Any:
    schema, path = node["schema"], node["path"]
    if node["alternatives"]:
        if action == f"variant:{path}":
            chosen = int(form[f"variant:{path}"])
            return default(resolve(node["alternatives"][chosen], schema["_root"]))
        return read(node["branch"], form, action)
    kind = schema.get("type")
    if kind == "object":
        return _read_object(node, form, action)
    if kind == "array":
        return _read_array(node, form, action)
    text = form.get(path, "")
    try:
        return _scalar(schema, text)
    except ValueError:
        return text


def read(node: dict[str, Any], form: Form, action: str) -> Any:
    """Applique une édition structurelle ou lit les valeurs du formulaire."""
    schema, path, value = node["schema"], node["path"], node["value"]
    if action == f"enable:{path}":
        return default(schema)
    if action == f"remove:{path}":
        return None
    if schema.get("type") == "preserved" or (value is None and node["optional"]):
        return value
    return _read_value(node, form, action)
