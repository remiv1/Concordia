# Modèles Concordia

[Retour au README — Fonctionnalités disponibles](../README.md#fonctionnalites-disponibles)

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
mapping: []
rules: []
decision_policy: {}
test_report: []
```

Pour les transformations, voir la syntaxe dans [la définition](#1g-création-de-nouveaux-champs-par-calculs) ci-après

Par la suite, une nouvelle fonctionnalité pourra être ajoutée pour permettre un chemin augmenté par l'IA pour générer un modèle complet à partir de simples indications textuelles via un fichier markdown ou un autre format textuel.

Les 4 états possibles d'un modèle sont :

| État | Description | Mutable | Production | Utilisable |
| --- | --- | --- | --- | --- |
| DRAFT | Le modèle est en cours de création et n'est pas encore prêt pour les tests ou l'utilisation. | Oui | Non | Non |
| TEST | Le modèle est en phase de test et peut être évalué pour sa validité et sa performance. | Oui | Non | Oui |
| SURVEY | Le modèle est en phase d'enquête ou de collecte de retours d'expérience. | Oui | Oui | Oui |
| AUTONOMOUS | Le modèle est considéré comme autonome et prêt pour une utilisation en production. | Non | Oui | Oui |

Une version `AUTONOMOUS` n'accepte plus de modification de contenu ou de métadonnées. Une requête identique reste autorisée, ainsi que l'archivage seul. Une nouvelle version peut être créée selon les règles de versionnement habituelles.

Une version archivée reste consultable et peut servir de base à une nouvelle version, mais elle ne peut pas être utilisée pour une nouvelle préparation, un nouveau run ou la relance d'un run échoué. Les runs déjà acceptés conservent leur modèle figé et les audits historiques restent consultables.

> L'identité du modèle est stockée dans `models`. Chaque version est stockée dans `model_versions`, identifiée par le couple `(model_id, version)` et liée au modèle par une clé étrangère. Les métadonnées sont enregistrées dans des colonnes ; les sources, transformations, mappings, règles, politiques et rapports sont conservés en JSONB SQLite. Le document complet est reconstitué à partir de ces éléments.

## 1. Transformations

> **La transformation, c'est _`Comment préparer les données`_**

Les transformations anticipées sont de plusieurs ordres :

- Universelles
- Propres au type de donnée
- Fonctions spécifiques

### 1.A. Universelles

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

### 1.B. String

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

### 1.C. Numeric

Fonctions spécifiques aux nombres à implémenter :

- `abs` : Renvoie la valeur absolue de la valeur (ex: (-5).abs() → 5)
- `negate` : Renvoie la valeur négative de la valeur (ex: 5.negate() → -5)
- `clamp` : Limite la valeur à un intervalle donné (ex: 10.clamp(0, 5) → 5)
- `add` : Ajoute une valeur à la valeur actuelle (ex: 5.add(3) → 8)
- `subtract` : Soustrait une valeur à la valeur actuelle (ex: 5.subtract(3) → 2)
- `multiply` : Multiplie la valeur actuelle par une autre valeur (ex: 5.multiply(3) → 15)
- `divide` : Divise la valeur actuelle par une autre valeur (ex: 6.divide(3) → 2)

L'arrondi passe par un cast decimal avec les paramètres `precision`, `scale` et `rounding`.

### 1.D. Dates

Fonctions spécifiques aux dates à implémenter :

- `formater` : Formate la date selon un certain format (ex: date.format("%Y-%m-%d") → "2024-06-05")
  - `date` : La date à formater (ex: "2024-06-05")
  - `format_str` : Le format de la date (ex: "%Y-%m-%d")
- `date_add` : Ajoute, jours, mois ou années à la date (ex: date.add(days=5) → "2024-06-10")
  - `date` : La date à laquelle ajouter des jours, mois ou années (ex: "2024-06-05")
  - `days` : Le nombre de jours à ajouter (ex: 5)
  - `months` : Le nombre de mois à ajouter (ex: 2)
  - `years` : Le nombre d'années à ajouter (ex: 1)
- `start_of_month` : Renvoie la date correspondant au premier jour du mois de la date (ex: date.start_of_month() → "2024-06-01")
- `end_of_month` : Renvoie la date correspondant au dernier jour du mois de la date (ex: date.end_of_month() → "2024-06-30")

### 1.E. Booleans

Fonctions spécifiques aux booléens à implémenter :

- `not` : Renvoie la valeur opposée du booléen (ex: True.not() → False)
- `and` : Renvoie le résultat de l'opération ET avec un autre booléen (ex: True.and(False) → False)
- `or` : Renvoie le résultat de l'opération OU avec un autre booléen (ex: True.or(False) → True)
- `xor` : Renvoie le résultat de l'opération OU exclusif avec un autre booléen (ex: True.xor(False) → True)

### 1.F. Fonctions personnalisées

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

### 1.G. Création de nouveaux champs par calculs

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

#### 1.G.i. Création Unary

Une valeur entre, une valeur sort. Par exemple, un nom et un prénom dans un même champs me permet de faire d'abord `nom-prenom` -> `nom` et `nom-prenom` -> `prénom`.

#### 1.G.ii. Création N-ary

Deux valeurs entrent, une valeur sort. Par exemple, on pourrait calculer on peut avoir un champ `amount` basé sur `credit` - `debit`.

## 2. Mapping

> **Le Mapping c'est _`Qu'est-ce qui peut être comparé ?`_**

Un mapping déclare qu'un champ de la source gauche et un champ de la souce droite peuvent être mis en relation par les règles du modèle. Un même champ peut appartenir à plusieurs mappings. Par exemple :

```yaml
mapping:
  - id: "date_from_value" # Référence par la suite
    left: "value_date"
    right: "date"

  - id: "date_from_booking" # On peut mettre aussi `date-from-booking`
    left: "booking_date"
    right: "date" # deuxième référencement de `date`

  - id: "description"
    left: "description_normalized" # utilisation d'un champ créé lors des transformations
    right: "description"

  - id: "amount"
    left: "amount"
    right: "amount_normalized"

  - id: "currency"
    left: "currency"
    right: "currency"

  - id: "reference"
    left: "reference"
    right: "reference"

  - id: "counterparty"
    left: "counterparty"
    right: "description" # deuxième référencement de `description`
```

La contrainte structurelle est donc la suivante :

- `id` unique dans la version du modèle
- `left` doit désigner un champ gauche disponible
- `right` doit désigner un champ droite disponible
- la paire `(left, right)` ne peut être présente qu'une fois

## 3. Les Rules (règles)

> **Les règles, c'est _`Comment évaluer chacun de ces chemins ?`_**

Les opérations se font toujours de la gauche vers la droite, d'où l'importance au départ de bien définir quels sont les opérations qui seront réalisées, quelle sera la sortie et comment je la récupèrerai.

Ces premières décisions amènent à un YAML de création qui ressemblerait à ça :

```yaml
rules:
  - id: "value_date_tolerance"
    mapping: "date_from_value"
    operation: "date_tolerance"
    parameters:
      days: 3
  
  - id: "booking_date_tolerance"
    mapping: "date_from_booking"
    operation: "date_tolerance"
    parameters:
      days: 3
  
  - id: "description_similarity"
    mapping: "description"
    operation: "string_similarity"
    parameters:
      threshold: 0.85
  
  - id: "counterparty_in_description"
    mapping: "counterparty"
    operation: "contains"
    personalized: true
  
  - id: "amount_match"
    mapping: "amount"
    operation: "numeric_less"
    parameters:
      equal_allowed: true
```

On a donc conceptuellement `source` → `transformation de sources` → `mapping de source + transfo` → `rules de mapping`

### 3.A. Règles générales

- `equal`: égalité stricte entre gauche et droite
- `not_equal`: inégalité entre gauche et droite
- `contains`: vérifie si la valeur gauche contient la valeur droite suivant la règle des ensembles. par exemple 8 contient 6 et -8 contient -3 et "textual" contient "text".

### 3.B. Règles pour les chaînes de caractères (String)

- `starts_with`: vérifie si la valeur gauche commence par la valeur droite
- `ends_with`: vérifie si la valeur gauche se termine par la valeur droite
- `string_similarity`: vérifie la similarité entre la valeur gauche et la valeur droite selon un seuil défini
  - `algorithm`: `levenshtein` (par défaut), `jaro_winkler` ou `token_set_ratio`
  - `threshold`: le seuil de similarité utilisé pour le `string_similarity` compris entre 0 et 1
- `regex_match`: retourne vrai lorsque la valeur gauche et la valeur droite satisfont toutes deux la même expression régulière.
  - `regex_expression`: l'expression régulière utilisée pour le `regex_match`
  - `regex_flags`: les drapeaux optionnels pour l'expression régulière (ex: `i` pour insensible à la casse)

La comparaison ne normalise pas la casse ni la ponctuation. `token_set_ratio`
découpe les chaînes sur les espaces blancs, ignore l'ordre et les doublons des mots et
peut donner un score de 1 lorsqu'un ensemble de mots est inclus dans l'autre.
Deux chaînes vides ont une similarité de 1 pour chaque algorithme.

### 3.C. Règles pour les nombres (Numeric)

- `numeric_less`: vérifie si la valeur gauche est inférieure à la valeur droite
  - `equal_allowed`: indique si l'égalité est autorisée pour le `numeric_less` (ex: `true` si la valeur gauche peut être égale à la valeur droite)
- `numeric_greater`: vérifie si la valeur gauche est supérieure à la valeur droite
  - `equal_allowed`: indique si l'égalité est autorisée pour le `numeric_greater` (ex: `true` si la valeur gauche peut être égale à la valeur droite)
- `numeric_tolerance`: vérifie si la valeur gauche est dans une tolérance définie autour de la valeur droite
  - `type`: pourra être `RELATIVE|ABSOLUTE`
  - `value`: la valeur de tolérance utilisée pour le `numeric_tolerance` en fonction du `type` défini. `0.05` pourra vouloir dire 5% si `type` est `RELATIVE` ou 0.05 unités si `type` est `ABSOLUTE`

### 3.D. Règles pour les dates (Date)

- `date_tolerance`: vérifie si la valeur gauche est dans une tolérance définie autour de la valeur droite. Un seul paramètre obligatoire non null est nécessaire, mais plusieurs peuvent être combinés pour une tolérance plus précise.
  - `years`: le nombre d'années de tolérance pour le `date_tolerance`
  - `months`: le nombre de mois de tolérance pour le `date_tolerance`
  - `days`: le nombre de jours de tolérance pour le `date_tolerance`
  - `hours`: le nombre d'heures de tolérance pour le `date_tolerance`
  - `minutes`: le nombre de minutes de tolérance pour le `date_tolerance`
  - `seconds`: le nombre de secondes de tolérance pour le `date_tolerance`
- `date_before`: vérifie si la valeur gauche est antérieure à la valeur droite
  - `equal_allowed`: indique si l'égalité est autorisée pour le `date_before` (ex: `true` si la date gauche peut être égale à la date droite)
- `date_after`: vérifie si la valeur gauche est postérieure à la valeur droite
  - `equal_allowed`: indique si l'égalité est autorisée pour le `date_after` (ex: `true` si la date gauche peut être égale à la date droite)

### 3.E. Règles pour les booléens (Boolean)

- `or`: vérifie si la valeur gauche est vraie ou la valeur droite est vraie
- `and`: vérifie si la valeur gauche est vraie et la valeur droite est vraie
- `xor`: vérifie si la valeur gauche est vraie ou la valeur droite est vraie, mais pas les deux

## 4. Decision Policy

> **La Decision Policy c'est _`Que faire des résultats produits par les règles ?`_**

Les `decision_policy` seront représentées sous la forme suivante dans le fichier de configuration YAML :

```yaml
decision_policy:
  rules:
    - rules: # au pluriel pour combiner plusieurs règles...
        - "regle_A"
        - "regle_B"
        - "regle_C"
      logic: "and" # ... suivant une logique ...
      stop: true # ... et un arrêt de l'évaluation des règles si cette combinaison est rencontrée...
      weight: 100
    - rule: "regle_A"
      weight: 45
    - rule: "regle_B"
      weight: 45
      stop: true
    - rule: "regle_C"
      weight: 15
    - rule: "regle_D"
      weight: -35 # des poids négatifs peuvent être utilisés pour pénaliser certaines règles
  thresholds:
    match: 85
    ambiguous: 65
```

Ainsi les règles des `decision_policy` sont les suivantes :

- Une rule peut être référencée autant de fois que nécessaire.
- exactement un de `rule` ou `rules` doit être présent pour chaque entrée de la decision `policy.rules`.
- `logic` doit être spécifié lorsque plusieurs règles sont combinées sous `rules` et interdit lorsqu'on utilise `rule` au singulier.
  - Doit être `and`, `or` ou `xor`
- `weight` peut être positif ou négatif.
- `stop` interrompt l'évaluation des règles si la condition est vérifiée, conserve le score accumulé et est :
  - facultatif, `false` par défaut.
  - n'agit que si la condition est vérifiée.
  - Le poids est appliqué avant le stop.
- l'évaluation suit l'ordre déclaré dans le fichier de configuration YAML.
- score >= match → MATCH
- ambiguous <= score < match → AMBIGUOUS
- score < ambiguous → NO_MATCH

## 5. Test_report

> **Les test_report c'est _`Quels sont les résultats des règles et de la décision policy ?`_**

L'atelier graphique produit la forme suivante (étape « Rapport de test ») :

```yaml
test_report:
  enabled: true
  metrics:
    - decision_distribution   # répartition des décisions
    - deterministic_coverage  # part décidée par une règle bloquante
    - rule_usage              # utilisation de chaque règle
    - score_distribution      # répartition des scores
```

Toute autre forme reste acceptée par le contrat et est conservée telle quelle par l'atelier. D'autres éléments pourront être définis par la suite.
