# Guide du modèle Concordia

`model.yml` ou `model.json` est un point de départ à compléter : les noms et types vides ne sont pas valides. Le JSON ne permet ni commentaires ni virgules finales. Pour vérifier le document sans le créer :

```sh
concordia model create model.yml --validate
# Ou, pour le format JSON :
concordia model create model.json --validate
```

Cette validation contrôle la structure, les références et les opérations vérifiables, mais ne garantit ni la validité des données réelles ni l'exécution du rapprochement. `--dry-run` simule la création sans persistance.

## Structure et champs

- `model` : `id` facultatif (`null` génère un UUID, sinon chaîne non vide), `name` non vide, `description`, `version` au format `majeure.mineure.correctif` sans zéros initiaux, `status` (`DRAFT`, `TEST`, `SURVEY`, `AUTONOMOUS`), `archived` booléen et `metadata` (`manager`, `author`, `created_at`, `updated_at` sont des chaînes ; entourer les dates de guillemets).
- `sources` : `left` et `right`, chacun avec `name` non vide, `description` et `fields`. Chaque champ a un `name` non vide, unique dans sa source, et un `type` : `string`, `date`, `float`, `boolean` ou `integer`.
- `transformations` prépare les champs ; `mapping` associe un champ gauche à un champ droit ; `rules` évalue ces mappings ; `decision_policy` décrit la décision. Ces sections peuvent être vides.
- `test_report` accepte une liste ou un objet ; ses éléments restent à définir.

## Transformations

Chaque transformation indique `source` (`left` ou `right`), `pipeline` non vide et exactement l'un de `input` ou `inputs`. `input` nomme un champ existant ; `output` est alors facultatif. `inputs` est une liste non vide de champs existants et impose un `output`. Les transformations sont ordonnées ; un champ produit par `output` peut être utilisé ensuite dans la même source ou un mapping.

Chaque étape du pipeline contient `operation` et, si nécessaire, `parameters`. Avec `input`, la valeur est implicite. Avec `inputs`, chaque étape précise dans `parameters` soit `value`, soit `values` (liste non vide), en référence à des champs de `inputs`. La dernière étape doit produire une seule valeur et ne peut utiliser `values`.

Exemple unaire, si `libelle` existe dans `left.fields` :

```json
{
  "source": "left",
  "input": "libelle",
  "output": "libelle_normalise",
  "pipeline": [{"operation": "strip"}, {"operation": "lower"}]
}
```

```yaml
source: left
input: libelle
output: libelle_normalise
pipeline:
  - operation: strip
  - operation: lower
```

Exemple n-aire, si `credit` et `debit` existent dans `right.fields` :

```json
{
  "source": "right",
  "inputs": ["credit", "debit"],
  "output": "montant",
  "pipeline": [
    {"operation": "subtract", "parameters": {"value": "credit", "decrement": "debit"}}
  ]
}
```

```yaml
source: right
inputs: [credit, debit]
output: montant
pipeline:
  - operation: subtract
    parameters:
      value: credit
      decrement: debit
```

### Opérations générales

| Opération | Paramètres et effet |
| --- | --- |
| `default` | `default` requis : valeur de remplacement de `null`. |
| `null_if` | `test` requis : comparaison, par exemple `== ""`. |
| `cast` | `target_type` requis : `str`/`string`, `bool`/`boolean`, `int`/`integer`, `float`, `decimal`, `date`, `datetime`. |

Pour `cast`, `decimal` exige `precision` entière positive et `scale` entier entre 0 et `precision`. `date` et `datetime` exigent `format_`, par exemple `"%Y-%m-%d"`. Pour `int` et `decimal`, `rounding` peut être `truncate`, `ceiling` ou `floor`. Les paramètres numériques ne s'appliquent pas aux dates, chaînes ou flottants ; `format_` ne s'applique pas aux types numériques.

### Opérations sur les chaînes

| Opération | Paramètres et effet |
| --- | --- |
| `strip`, `lstrip`, `rstrip` | Suppriment les espaces en bordure, à gauche ou à droite. |
| `lower`, `upper`, `capitalize`, `casefold` | Modifient la casse. |
| `replace` | `old`, `new` requis : remplacement littéral. |
| `regex_replace` | `pattern`, `replacement` requis : remplacement par expression régulière. |
| `remove_prefix`, `remove_suffix` | `prefix` ou `suffix` requis. |
| `substring` | `start`, `end` entiers requis ; fin exclue. |
| `normalize_whitespace` | Réduit les espaces successifs et retire ceux en bordure. |
| `remove_accents` | Supprime les accents. |
| `alphanumeric_only` | Ne garde que les lettres ASCII et chiffres. |

### Opérations numériques

`abs` et `negate` n'ont pas de paramètres. `clamp` exige `min_value` et `max_value` ; `add` exige `increment` ; `subtract`, `decrement` ; `multiply`, `factor` ; `divide`, `divisor`. Les opérandes arithmétiques doivent avoir des types numériques identiques. La division entière est une division au plancher ; le diviseur ne peut pas être nul.

### Opérations sur les dates

- `formater` : `format_str` requis, par exemple `"%Y-%m-%d"`.
- `date_add` : `days`, `months`, `years` entiers facultatifs, chacun à 0 par défaut.
- `start_of_month`, `end_of_month` : aucun paramètre.

`date_add`, `start_of_month` et `end_of_month` attendent une date `YYYY-MM-DD`.

### Opérations booléennes

`not` n'a pas de paramètre. `and`, `or`, `xor` exigent `other`. Les entrées booléennes acceptent les booléens, 0, 1 et les chaînes `true`, `false`, `yes`, `no`, `1`, `0`.

## Mappings

Chaque élément a un `id` unique et les champs `left` et `right`, qui doivent exister dans leur source ou avoir été produits par une transformation. Une même paire `left`/`right` ne peut pas être déclarée deux fois.

```json
{"id": "montant", "left": "montant_banque", "right": "montant"}
```

```yaml
id: montant
left: montant_banque
right: montant
```

## Règles

Chaque règle possède un `id` unique, un `mapping` existant, une `operation`, un objet `parameters` facultatif et `personalized` facultatif (`false` par défaut). La validation des règles personnalisées n'est pas encore disponible. Les comparaisons s'effectuent de gauche à droite.

| Catégorie | Opération | Paramètres et effet |
| --- | --- | --- |
| Générales | `equal`, `not_equal` | Égalité ou inégalité. |
| Générales | `contains` | La gauche contient la droite ; pour les nombres, compare les valeurs absolues. |
| Chaînes | `starts_with`, `ends_with` | La gauche commence ou finit par la droite. |
| Chaînes | `string_similarity` | `threshold` requis entre 0 et 1 ; `algorithm` : `levenshtein` (défaut), `jaro_winkler` ou `token_set_ratio`. |
| Chaînes | `regex_match` | `regex_expression` requis ; `regex_flags` facultatif, combinaison de `i`, `m`, `s`, `x`. |
| Numériques | `numeric_less`, `numeric_greater` | `equal_allowed` facultatif, `false` par défaut. |
| Numériques | `numeric_tolerance` | `type` ou `type_` requis (`RELATIVE` ou `ABSOLUTE`), jamais les deux ; `value` numérique requis. Tolérance relative calculée par rapport à la valeur droite, qui ne peut être nulle. |
| Dates | `date_tolerance` | `years`, `months`, `days`, `hours`, `minutes`, `seconds` entiers facultatifs, à 0 par défaut. |
| Dates | `date_before`, `date_after` | `equal_allowed` facultatif, `false` par défaut. |
| Booléens | `and`, `or`, `xor` | Opération logique entre gauche et droite. |

Exemple :

```json
{"id": "montants_egaux", "mapping": "montant", "operation": "equal"}
```

```yaml
id: montants_egaux
mapping: montant
operation: equal
```

## Politique de décision

`decision_policy.rules` est une liste ordonnée. Chaque entrée contient `weight` numérique et exactement l'un de `rule` (identifiant) ou `rules` (liste non vide d'identifiants). Avec `rules`, `logic` est obligatoire (`and`, `or`, `xor`) ; avec `rule`, il est interdit. `stop` est facultatif et vaut `false` par défaut. Les poids peuvent être négatifs ; lorsqu'une condition est vérifiée, son poids est appliqué avant un éventuel arrêt.

`thresholds` est facultatif. Lorsqu'il est présent, `match` et `ambiguous` sont numériques et `ambiguous` doit être inférieur ou égal à `match`. Le score supérieur ou égal à `match` donne `MATCH`, celui supérieur ou égal à `ambiguous` donne `AMBIGUOUS`, sinon `NO_MATCH`.

```json
{
  "rules": [{"rule": "montants_egaux", "weight": 100, "stop": true}],
  "thresholds": {"match": 85, "ambiguous": 65}
}
```

```yaml
rules:
  - rule: montants_egaux
    weight: 100
    stop: true
thresholds:
  match: 85
  ambiguous: 65
```
