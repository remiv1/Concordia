# Modèles Concordia

Les modèles sont au centre du projet `Concordia`. C'est donc un pivot central du projet. Le modèle peut être créé par l'API, via la [CLI](./interfaces/cli/10_cli.md) ou la [GUI](./interfaces/gui/20_gui.md).

Via la GUI, c'est la responsabilité de `Concordia-GUI` de fournir une donnée construite suivant le modèle contractuel attendu par l'API.

Pour ce qui est de la CLI, un modèle de fichier `yaml` ou `json` (template) est fourni à l'utilisateur via la CLI afin de faciliter la création d'un fichier conforme et versionnable par la commande `concordia models template`.

Le modèle utiliserait une structure comme la suivante :

```mermaid
---
config:
  theme: base
  themeVariables:
    clusterBkg: "#ffffff"
    clusterBorderColor: "#00b4c6"
    clusterTextColor: "#05050505"
    primaryColor: "#f5f5f5"
    primaryTextColor: "#1b2a41"
    primaryBorderColor: "#00b4c6"
    secondaryColor: "#00b4c6"
    lineColor: "#00b4c6"
---
flowchart TD
  transfo["TRANSFORMATIONS préparation des données ?"]
  mapping["MAPPING quels champs comparer ?"]
  rules["RULES comment les comparer ?"]
  dp["DECISION POLICY Que décider ?"]
  Input -->|Parsing/Cast| transfo
  transfo --> mapping
  mapping --> rules
  rules --> dp

```

Le template pourrait ressembler à ceci :

```yaml
model:
  id: null
  name: ""
  description: |
    Description de mon modèle
    Sur une ou plusieurs lignes
  version: "0.1.0" # Major.Minor.Patch
  status: DRAFT # DRAFT|TEST|SURVEY|AUTONOMOUS
  archived: false # true|false
  metadata:
    manager: "" # Name of the model manager
    author: "" # Name of the model author
    created_at: "" # Creation timestamp of the model
    updated_at: "" # Last update timestamp of the model

sources:
  left:
    name: ""
    description: ""
    fields:
      - name: ""
        type: "" # string|date|float|boolean|integer
  right:
    name: ""
    description: ""
    fields:
      - name: ""
        type: "" # string|date|float|boolean|integer

transformations: []

mapping:
  - left: ""
    right: ""

rules: []
tests: []
decision_policy: {}
```

Pour les transformations, voir la syntaxe dans [la définition](#création-de-nouveaux-champs-par-calculs) ci-après

Par la suite, une nouvelle fonctionnalité pourra être ajoutée pour permettre un chemin augmenté par l'IA pour générer un modèle complet à partir de simples indications textuelles via un fichier markdown ou un autre format textuel.

Les 4 états possibles d'un modèle sont :

| État | Description | Mutable | Production | Utilisable |
| --- | --- | --- | --- | --- |
| DRAFT | Le modèle est en cours de création et n'est pas encore prêt pour les tests ou l'utilisation. | Oui | Non | Non |
| TEST | Le modèle est en phase de test et peut être évalué pour sa validité et sa performance. | Oui | Non | Oui |
| SURVEY | Le modèle est en phase d'enquête ou de collecte de retours d'expérience. | Oui | Oui | Oui |
| AUTONOMOUS | Le modèle est considéré comme autonome et prêt pour une utilisation en production. | Non | Oui | Oui |

## Transformations

Les transformations anticipées sont de plusieurs ordres :

- Universelles
- Propres au type de donnée
- Fonctions spécifiques

### Universelles

| Transformation | Entrée | Sortie | Exemple |
| --- | --- | --- | --- |
| `default` | any | même type | null → "UNKNOWN" |
| `null_if` | any | même type / null | "" → null |
| `cast` | any | type cible | "123" → 123 |
| `personalized` | any | suivant fonction | suivant fonction |

- `cast` : Convertit la valeur en un autre type numérique (ex: "123".cast(int) → 123)
  - `str` : Chaîne de caractères
  - `bool`: Booléen
  - `int` : Nombre entier
    - `rounding` : Mode d'arrondi `TRUNCATE|CEILING|FLOOR`
  - `float` : Nombre à virgule flottante
  - `decimal` : Nombre décimal fini
    - `precision` : Nombre de chiffres significatifs du nombre
    - `scale` : Nombre de chiffres après la virgule du nombre
    - `rounding` : Mode d'arrondi `TRUNCATE|CEILING|FLOOR`
  - `date` : Date ou datetime en fonction du format spécifié
    - `formater` : Format de la date (ex: "%Y-%m-%d")

> On ne garde volontairement que les trois modes d'arrondi `TRUNCATE|CEILING|FLOOR` pour les conversions numériques. Tout autre arrondi devra se faire via des fonctions personnalisées implémentées par l'administrateur.

### String

Normalisations de base :

- `strip` : Supprime les espaces en début et fin de chaîne
- `lstrip` : Supprime les espaces en début de chaîne
- `rstrip` : Supprime les espaces en fin de chaîne
- `lower` : Convertit la chaîne en minuscules
- `upper` : Convertit la chaîne en majuscules
- `capitalize` : Met en majuscule la première lettre de la chaîne
- `casefold` : Convertit la chaîne en minuscules de manière insensible à la casse
- `replace` : Remplace une sous-chaîne par une autre (ex: "hello".replace("h", "H") → "Hello")
  - `value` : La sous-chaîne à remplacer
  - `old` : La sous-chaîne à remplacer
  - `new` : La sous-chaîne de remplacement
- `regex_replace` : Remplace les occurrences correspondant à une expression régulière par une autre (ex: "hello123".regex_replace("\d", "") → "hello")
  - `value` : La chaîne sur laquelle appliquer l'expression régulière
  - `pattern` : L'expression régulière à rechercher
  - `replacement` : La chaîne de remplacement
- `remove_prefix` : Supprime un préfixe donné de la chaîne (ex: "unhappy".remove_prefix("un") → "happy")
  - `value` : La chaîne sur laquelle supprimer le préfixe
  - `prefix` : Le préfixe à supprimer
- `remove_suffix` : Supprime un suffixe donné de la chaîne (ex: "happiness".remove_suffix("ness") → "happi")
  - `value` : La chaîne sur laquelle supprimer le suffixe
  - `suffix` : Le suffixe à supprimer
- `substring` : Extrait une sous-chaîne de la chaîne (ex: "hello".substring(1, 4) → "ell")
  - `value` : La chaîne sur laquelle extraire la sous-chaîne
  - `start` : L'index de début de la sous-chaîne
  - `end` : L'index de fin de la sous-chaîne

Fonctions spécifiques aux chaînes de caractères à implémenter :

- `normalize_whitespace` : Remplace les séquences d'espaces par un seul espace et supprime les espaces en début et fin de chaîne (ex: "  hello   world  ".normalize_whitespace() → "hello world")
- `remove_accents` : Supprime les accents des caractères de la chaîne (ex: "café".remove_accents() → "cafe")
- `alphanumeric_only` : Supprime tous les caractères non alphanumériques de la chaîne (ex: "hello!123".alphanumeric_only() → "hello123")

### Numeric

Fonctions spécifiques aux nombres à implémenter :

- `abs` : Renvoie la valeur absolue de la valeur (ex: (-5).abs() → 5)
- `negate` : Renvoie la valeur négative de la valeur (ex: 5.negate() → -5)
- `clamp` : Limite la valeur à un intervalle donné (ex: 10.clamp(0, 5) → 5)
- `add` : Ajoute une valeur à la valeur actuelle (ex: 5.add(3) → 8)
- `subtract` : Soustrait une valeur à la valeur actuelle (ex: 5.subtract(3) → 2)
- `multiply` : Multiplie la valeur actuelle par une autre valeur (ex: 5.multiply(3) → 15)
- `divide` : Divise la valeur actuelle par une autre valeur (ex: 6.divide(3) → 2)

L'arrondi passe par un cast decimal avec les paramètres `precision`, `scale` et `rounding`.

### Dates

Fonctions spécifiques aux dates à implémenter :

- `formater` : Formate la date selon un certain format (ex: date.format("%Y-%m-%d") → "2024-06-05")
  - `date` : La date à formater (ex: "2024-06-05")
  - `format_str` : Le format de la date (ex: "%Y-%m-%d")
- `add` : Ajoute, jours, mois ou années à la date (ex: date.add(days=5) → "2024-06-10")
  - `date` : La date à laquelle ajouter des jours, mois ou années (ex: "2024-06-05")
  - `days` : Le nombre de jours à ajouter (ex: 5)
  - `months` : Le nombre de mois à ajouter (ex: 2)
  - `years` : Le nombre d'années à ajouter (ex: 1)
- `start_of_month` : Renvoie la date correspondant au premier jour du mois de la date (ex: date.start_of_month() → "2024-06-01")
- `end_of_month` : Renvoie la date correspondant au dernier jour du mois de la date (ex: date.end_of_month() → "2024-06-30")

### Booleans

Fonctions spécifiques aux booléens à implémenter :

- `not` : Renvoie la valeur opposée du booléen (ex: True.not() → False)
- `and` : Renvoie le résultat de l'opération ET avec un autre booléen (ex: True.and(False) → False)
- `or` : Renvoie le résultat de l'opération OU avec un autre booléen (ex: True.or(False) → True)
- `xor` : Renvoie le résultat de l'opération OU exclusif avec un autre booléen (ex: True.xor(False) → True)

### Fonctions personnalisées

> Les fonctions personnalisées font partie d'une extension de confiance installée par l'administratue, pas un mécanisme de script utilisateur.

On envisagera la création de créations personnalisées par l'administrateur. Celles-ci devront être écrites en python dans un module spécifique, et un fichier `__init__.py` exposant l'ensemble des fonctions personnalisées. Le dossier sera alors monté en volume en lecture seule dans l'application.

Les fonctions pourront être importées dans une fonction spécifique.

Le fichier d'initialisation du module devra être cohérent avec le fichier de configuration.

```yaml
# /opt/config.yaml
personalized:
  enabled: false
  module: personalized
  version: 0.0.1
  author: Remi Verschuur
  validated: true
```

```python
# ./personalized/__init__.py
from __future__ import annotations

__version__ = "0.0.1"
__author__ = "Remi Verschuur"
__validated__ = True

__all__ = []
```

```python
from importlib import import_module
from typing import Any, Callable

TransformationFunction = Callable[..., Any]


def load_personalized_functions() -> dict[str, TransformationFunction]:
    module = import_module("personalized_folder")
    exported_names = getattr(module, "__all__", [])

    registry: dict[str, TransformationFunction] = {}

    for name in exported_names:
        function = getattr(module, name, None)

        if function is None:
            raise RuntimeError(f"Function '{name}' not found in module 'personalized_folder'")

        if not callable(function):
            raise TypeError(f"Function '{name}' in module 'personalized_folder' is not callable")
        
        registry[name] = function

    return registry

def execute_personalized(
    registry: dict[str, TransformationFunction],
    function_name: str,
    value: Any,
    parameters: dict[str, Any],
) -> Any:
    try:
        function = registry[function_name]
    except KeyError as exc:
        raise ValueError(
            f"Fonction personnalisée inconnue : {function_name}"
        ) from exc

    return function(value, **parameters)
```

### Création de nouveaux champs par calculs

On devrait pouvoir calculer de nouveaux champs, mais avec soit `un champs` → `nouveau champs` basé sur une opération unitaire (Unary), soit `deux champs` → `nouveau champs` basé sur une opération binaire (N-ary).

On utilisera une syntaxe différente dans le yaml pour le déterminer

```yaml
# Unaire in-place
- source: right
  input: supplier_name
  pipeline:
    - operation: strip
    - operation: casefold

# Unaire
- source: right
  input: supplier_name
  output: supplier_name_normalized
  pipeline:
    - operation: strip # ici value est implicite
    - operation: casefold

# N-aire
- source: right
  inputs:  # ici on a un 's' à la fin de input
    - credit
    - debit
  output: "amount_normalized"
  pipeline:
    - operation: "cast"
      parameters:
        values: # ici values indique l'application de l'opération à chacun
          - "debit"
          - "credit"
        target_type: "decimal"
        precision: 7
        scale: 2
        rounding: "truncate"

    - operation: "subtract"
      parameters:
        value: "credit"
        decrement: "debit"
```

#### Création Unary

Une valeur entre, une valeur sort. Par exemple, un nom et un prénom dans un même champs me permet de faire d'abord `nom-prenom` -> `nom` et `nom-prenom` -> `prénom`.

#### Création N-ary

Deux valeurs entrent, une valeur sort. Par exemple, on pourrait calculer on peut avoir un champ `amount` basé sur `credit` - `debit`.
