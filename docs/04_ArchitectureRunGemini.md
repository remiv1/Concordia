# Architecture détaillée du Run Concordia

Ce document détaille une architecture concrète pour l'exécution (**Run**) d'un modèle de rapprochement Concordia sur deux jeux de données. Il prolonge et approfondit l'option 2 (*Exécution par lots avec suivi des runs*) retenue dans [04_ArchitectureRun.md](./04_ArchitectureRun.md), tout en s'alignant sur :

- les niveaux de persistance et d'abstraction définis dans [01_Definitions.md](./01_Definitions.md) ;
- la topologie réseau multi-ports décrite dans [02_Architecture.md](./02_Architecture.md) ;
- la sémantique déclarative des modèles formalisée dans [03_Models.md](./03_Models.md) ;
- les parcours d'utilisation prévus par la CLI dans [10_cli.md](./interfaces/cli/10_cli.md) ;
- les composants déjà implémentés dans [`src/core/`](../src/core/).

---

## 1. Principes directeurs

L'architecture du Run repose sur **quatre principes structurants** :

1. **Séparation stricte entre calcul métier et infrastructure** : le moteur de rapprochement (`engine/`) est un module Python **pur, déterministe et sans état**, dépourvu de toute dépendance à FastAPI, HTTP ou SQLAlchemy. Pour une même version de modèle et les mêmes données d'entrée, il produit toujours exactement le même résultat et la même trace explicative.
2. **Traçabilité explicite du Run** : toute exécution — qu'elle porte sur des fichiers préalablement ingérés via `:39270` ou sur un payload JSON contractuel transmis directement à `:39000` — matérialise une entité `Run` identifiée par un UUID, rattachée à une version figée `(model_id, model_version)` du modèle.
3. **Immutabilité des rôles `left` et `right` par Run** : le côté (`left` ou `right`) d'un jeu de données est porté par la liaison avec le `Run` (`left_input_id`, `right_input_id`), et non déduit de la colonne mutable `inputs.side` de la table des entrées. Un même fichier (même empreinte SHA-256) peut ainsi être comparé ou réutilisé dans différents runs sans effet de bord.
4. **Explicabilité native et ouverture vers la V1** : le résultat ne se limite pas à une étiquette `MATCH` / `NO_MATCH`. Il conserve le score, les règles déclenchées, les courts-circuits (`stop: true`) et distingue les conflits de cardinalité (`AMBIGUOUS`), préparant l'intervention contrôlée de l'assistance IA (`:39272`) et de la revue humaine.

### Découpage en trois couches

| Couche | Composants principaux | Responsabilité |
| --- | --- | --- |
| **1. Domaine pur (Moteur)** | `src/core/engine/` | Validation d'exécutabilité, typage des sources, transformations, génération de candidats, évaluation des règles/politique, résolution des conflits et calcul des métriques. |
| **2. Orchestration & Persistance** | `repositories/run.py`, `models/database/run.py`, `worker/` | Réception et enregistrement des demandes de run, file d'exécution SQLite (mode WAL), cycle de vie (`PENDING` → `RUNNING` → `COMPLETED` \| `FAILED`), conservation des bilans. |
| **3. Ports d'exposition & Délivrance** | `api_core` (`:39000`), `api_output` (`:39271`) | Soumission et suivi contractuel JSON sur `:39000` ; export et formatage de fichiers (`CSV`, `JSON`) sur `:39271`. |

---

## 2. Vue d'ensemble des flux et composants

### Topologie d'exécution dans le conteneur Core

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
flowchart LR
    subgraph Client["Environnement Client (CLI / GUI / Intégration)"]
        F["Fichiers CSV / XLSX / JSON"]
        J["JSON contractuel direct"]
        OUT_CLI["Récupération JSON / CSV"]
    end

    subgraph CoreContainer["Conteneur Concordia Core (supervisord)"]
        API_IN["API Input :39270"]
        API_CORE["API Core :39000"]
        WORKER["Worker de Run"]
        ENGINE["Moteur déterministe (engine/)"]
        API_OUT["API Output :39271"]
        API_AI["API IA :39272 (V1)"]

        subgraph SQLite["SQLite (/data/concordia.db - WAL)"]
            T_IN[("inputs")]
            T_MOD[("models / model_versions")]
            T_RUN[("runs / run_results")]
        end
    end

    F -->|"POST /input/submit"| API_IN
    API_IN --> T_IN
    J -->|"POST /run"| API_CORE
    T_IN -.->|"left_id, right_id"| API_CORE
    T_MOD --> API_CORE
    API_CORE -->|"Création PENDING"| T_RUN
    T_RUN <-->|"Claim RUNNING & Écriture résultats"| WORKER
    T_IN --> WORKER
    T_MOD --> WORKER
    WORKER --> ENGINE
    T_RUN -->|"GET /run/{id}/results"| API_CORE
    T_RUN -->|"GET /output/{id}"| API_OUT
    API_CORE --> OUT_CLI
    API_OUT --> OUT_CLI
    T_RUN -.->|"Exceptions / AMBIGUOUS"| API_AI
```

### Déroulement temporel d'un Run

Le diagramme suivant illustre le parcours nominal avec pré-ingestion de fichiers (workflow principal de la [CLI](./interfaces/cli/10_cli.md)) :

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
sequenceDiagram
    actor U as Client (CLI)
    participant IN as API Input (:39270)
    participant CORE as API Core (:39000)
    participant DB as SQLite (WAL)
    participant W as Worker
    participant ENG as Engine (Domaine)
    participant OUT as API Output (:39271)

    U->>IN: POST /input/submit (fichier gauche)
    IN->>DB: Convertit & persiste Dataset
    IN-->>U: left_uuid

    U->>IN: POST /input/submit (fichier droit)
    IN->>DB: Convertit & persiste Dataset
    IN-->>U: right_uuid

    U->>CORE: POST /run (model_id, left_uuid, right_uuid)
    CORE->>DB: Vérifie modèle (statut != DRAFT) & existence inputs
    CORE->>DB: Insère Run (status = PENDING)
    CORE-->>U: 202 Accepted (run_id, status = PENDING)

    W->>DB: Claim atomique du Run (status = RUNNING)
    W->>DB: Charge ModelDocument + Datasets gauche & droit
    W->>ENG: execute_reconciliation(model_doc, left_data, right_data)
    ENG-->>W: EngineReport (results + summary)
    W->>DB: Persiste summary & results (status = COMPLETED)

    alt Sortie contractuelle (stdout / API)
        U->>CORE: GET /run/{run_id}/results
        CORE->>DB: Lit résultats du Run
        CORE-->>U: 200 OK (JSON contractuel)
    else Sortie fichier (CSV / JSON)
        U->>OUT: GET /output/{run_id}?format=csv&wait_timeout=30
        OUT->>DB: Attend COMPLETED puis lit résultats
        OUT-->>U: 200 OK (Flux CSV / JSON)
    end
```

> **Mode synchrone court (`?wait=true`)** : pour les petits volumes ou les appels interactifs simples, `POST /run?wait=true&timeout=15` permet à `api_core` d'attendre la complétion (ou d'invoquer directement `engine/` sous seuil) et de retourner `200 OK` dès que le run est terminé, ou `202 Accepted` si le délai d'attente est dépassé.

---

## 3. Architecture interne du Moteur de Rapprochement (`src/core/engine/`)

Le moteur traite une exécution sous la forme d'un pipeline déterministe en **6 étapes** :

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
    E1["1. Validation d'exécutabilité (validator.py)"]
    E2["2. Indexation & coercition des sources (loader.py)"]
    E3["3. Pipelines de transformations (transformer.py)"]
    E4["4. Génération de couples candidats (candidates.py)"]
    E5["5. Évaluation paresseuse Règles & DecisionPolicy (evaluator.py)"]
    E6["6. Résolution globale, conflits & métriques (resolver.py)"]

    E1 --> E2 --> E3 --> E4 --> E5 --> E6
```

### 3.1. Étape 1 — Validation d'exécutabilité (`engine/validator.py`)

Le contrat Pydantic [`ModelDocument`](../src/core/models/contracts/model.py) garantit la validité **structurelle** d'un modèle, y compris à l'état `DRAFT`. Avant de lancer un Run, `validator.py` vérifie sa **validité opérationnelle** :

1. **État du modèle** :
   - `model.archived` doit être `False` ;
   - `model.status` doit appartenir à `{"TEST", "SURVEY", "AUTONOMOUS"}` (un modèle `DRAFT` est refusé avec une erreur explicite `ModelNotExecutableError`).
2. **Complétude de la politique de décision** :
   - `decision_policy.thresholds` ne doit pas être `None` ;
   - `decision_policy.rules` doit comporter au moins une règle de décision.
3. **Résolution statique des opérations** :
   - Chaque `operation` déclarée dans `transformations[].pipeline` doit exister dans le registre `functions.transformation.MAPPER` (ou dans le registre `personalized` si l'extension est activée et validée dans [`config.yml`](../src/core/config.yml)).
   - Chaque `operation` déclarée dans `rules[]` doit exister dans le registre unifié des règles (`functions.rules.MAPPER`), ou dans `personalized` lorsque `rule.personalized is True`.
4. **Cohérence statique des paramètres** : vérification des signatures attendues par chaque opération (noms des paramètres obligatoires, types de tolérance, modes d'arrondi) avant de parcourir la moindre ligne de données.

### 3.2. Étape 2 — Chargement, indexation et coercition des sources (`engine/loader.py`)

À la sortie de [`normalize.py`](../src/core/functions/normalize.py), un `Dataset` est une `list[dict[str, Scalar]]`, mais le typage réel des valeurs dépend du format d'origine :

- un import **CSV** via `csv.DictReader` produit uniquement des chaînes (`str`) — y compris `""` pour une cellule vide et `"125.50"` pour un flottant ;
- un import **JSON** ou **XLSX** produit déjà des `int`, `float`, `bool`, `str` ou `None`.

Pour garantir un déterminisme total quel que soit le canal d'ingestion, `loader.py` normalise chaque côté (`left` et `right`) selon la déclaration `sources.<side>.fields` :

1. **Attribution d'un index technique immuable** : chaque enregistrement est encapsulé dans une structure interne `IndexedRow(index: int, raw: dict[str, Any], values: dict[str, Any])` où `index` est sa position d'origine (`0..N-1`). Le modèle ne requérant pas de clé primaire métier obligatoire, cet index sert de référence unique et stable dans tout le rapport de rapprochement.
2. **Vérification des colonnes requises** : toute colonne déclarée dans `sources.<side>.fields` doit exister dans les enregistrements du jeu de données correspondant (une absence d'en-tête lève immédiatement une `SourceSchemaMismatchError` identifiant le côté et les champs manquants). Les colonnes supplémentaires présentes dans la source mais non déclarées dans le modèle sont ignorées dans l'espace de calcul `values`, tout en restant restituables via `raw` si nécessaire.
3. **Coercition homogène vers les types du contrat** :

| Type déclaré (`SourceField.type`) | Valeurs considérées nulles (`None`) | Règle de conversion Python cible |
| --- | --- | --- |
| `string` | `None` | `str(val)` (une chaîne vide `""` reste `""` jusqu'à un éventuel `null_if`) |
| `integer` | `None`, `""` (en CSV) | `int` exact (rejette les flottants non entiers et les booléens) |
| `float` | `None`, `""` (en CSV) | `float(val)` (rejette les booléens et les valeurs `NaN`/`Inf`) |
| `boolean` | `None`, `""` (en CSV) | `bool` natif ou chaînes insensibles à la casse `{"true", "1", "yes"}` / `{"false", "0", "no"}` |
| `date` | `None`, `""` (en CSV) | `datetime.date` (format ISO `YYYY-MM-DD` par défaut ; tout format exotique entre comme `string` puis utilise la transformation `cast` avec `format_`) |

En cas d'échec de conversion sur une cellule, le moteur remonte une erreur structurée précisant `(side, row_index, field_name, raw_value, expected_type)`.

### 3.3. Étape 3 — Exécution des pipelines de transformations (`engine/transformer.py`)

Les transformations déclarées dans `document.transformations` sont appliquées séquentiellement au jeu de données indiqué par `transformation.source` (`left` ou `right`), en travaillant sur `IndexedRow.values`.

Conformément à [03_Models.md](./03_Models.md), trois formes sont prises en charge :

1. **Transformation unaire sur place (`input` défini, `output` absent)** :
   - Valeur initiale : `current = row.values[input]`.
   - Chaque `Operation` du `pipeline` est appliquée successivement : `current = apply_unary(op, current)`.
   - Résultat affecté à `row.values[input] = current`.
2. **Transformation unaire avec création de champ (`input` et `output` définis)** :
   - Même exécution du pipeline à partir de `row.values[input]`, sans modifier le champ source.
   - Résultat affecté à `row.values[output] = current`.
3. **Transformation n-aire avec création de champ (`inputs` et `output` définis)** :
   - Création d'un espace de travail isolé pour la ligne : `workspace = {name: row.values[name] for name in inputs}`.
   - Pour chaque `Operation` du `pipeline` :
     - **Mode vectorisé (`parameters.values` présent)** : l'opération unaire (ex. `cast` vers `Decimal`) est appliquée à chaque clé listée dans `values`, mettant à jour `workspace[key]` ;
     - **Mode réduction / binaire (`parameters.value` présent)** : la valeur principale est lue dans `workspace[parameters["value"]]`, et tout opérande secondaire référençant un champ de `workspace` (ex. `decrement: "debit"`, `increment`, `factor`, `divisor`, `other`) est résolu depuis `workspace` avant d'appeler l'opération. La valeur produite devient le résultat courant de l'étape.
   - À la fin du pipeline, la dernière valeur produite est affectée à `row.values[output]`.

**Comportement face à `None` dans un pipeline** :

- Les opérations `default` et `null_if` acceptent explicitement `None` en entrée.
- Pour toute autre opération standard (`strip`, `lower`, `abs`, `date_add`, etc.), si l'entrée (ou l'un des opérandes requis d'une opération arithmétique) vaut `None`, l'étape propage `None` sans lever d'exception fatale, sauf si une opération `cast` est invoquée sans traitement préalable des nuls.

### 3.4. Étape 4 — Génération des couples candidats (`engine/candidates.py`)

Afin de permettre l'évolution fluide du MVP vers de plus grands volumes (Architecture 3 de [04_ArchitectureRun.md](./04_ArchitectureRun.md)), la recherche de candidats est isolée derrière un protocole Python :

```python
class CandidateGenerator(Protocol):
    def generate(
        self,
        left_rows: Sequence[IndexedRow],
        right_rows: Sequence[IndexedRow],
        document: ModelDocument,
    ) -> Iterable[tuple[IndexedRow, IndexedRow]]: ...
```

**Stratégie en deux niveaux pour le MVP (`InMemoryCandidateGenerator`)** :

1. **Optimisation automatique par pré-indexation (*Hash Blocking*)** :
   - Si l'analyse statique de `decision_policy` montre qu'une règle d'égalité stricte (`operation == "equal"`, non personnalisée) est **indispensable** pour atteindre le seuil `thresholds.ambiguous` (par exemple la somme maximale des poids atteignables sans cette règle est strictement inférieure à `thresholds.ambiguous`), le générateur indexe la source droite dans une table de hachage sur le champ droit de ce mapping (`dict[Hashable, list[IndexedRow]]`).
   - Seuls les couples partageant la même clé non nulle sont émis, ramenant la complexité de $\mathcal{O}(N \times M)$ à $\mathcal{O}(N + M)$ tout en préservant **exactement** la sémantique déterministe du modèle.
2. **Repli sur le produit cartésien borné** :
   - Lorsqu'aucune égalité stricte bloquante ne peut être déduite avec certitude (modèles purement basés sur des tolérances de dates, tolérances numériques et similarités de chaînes), le générateur parcourt le produit cartésien `left × right`.
   - Un garde-fou configurable (`max_candidate_pairs`, par ex. `1_000_000`) vérifie $N \times M$ avant démarrage afin d'échouer proprement (`CandidateLimitExceededError`) plutôt que de saturer la mémoire du worker.

### 3.5. Étape 5 — Évaluation paresseuse des règles et de la `DecisionPolicy` (`engine/evaluator.py`)

Pour chaque couple candidat `(left_row, right_row)` émis à l'étape 4 :

1. **Mémoïsation locale au couple** :
   - Un dictionnaire `rule_cache: dict[str, RuleOutcome]` stocke le résultat des règles déjà évaluées pour ce couple précis. Une règle référencée dans plusieurs entrées de `decision_policy.rules` n'est calculée qu'**une seule fois** par couple.
2. **Évaluation paresseuse (*Lazy Evaluation*)** :
   - Le moteur ne calcule pas toutes les règles de `document.rules` d'emblée : il parcourt `decision_policy.rules` dans l'ordre déclaré et n'évalue que les règles nécessaires.
   - Si une entrée de politique avec `stop: true` (par ex. égalité exacte sur référence + montant) est vérifiée en tête, les règles coûteuses situées plus bas (comme `string_similarity` par distance de Levenshtein) ne sont jamais appelées.
3. **Sémantique des valeurs nulles dans les règles** :
   - Lorsqu'une règle compare `left_val` et `right_val` issus d'un `Mapping` :
     - pour `equal` / `not_equal`, si l'un des deux opérandes vaut `None`, la règle retourne `False` avec le motif `SKIPPED_NULL` (deux valeurs absentes `None` et `None` ne constituent pas une preuve de concordance métier par défaut) ;
     - pour toutes les règles typées (`numeric_*`, `date_*`, `string_*`, booléennes), la présence d'un `None` retourne également `False` avec `SKIPPED_NULL` au lieu de lever un `TypeError`.
4. **Calcul du score et classification unitaire du couple** :
   - Initialisation : `score = 0.0`, `stopped_early = False`.
   - Pour chaque `PolicyRule` :
     - si `rule` simple : `matched = eval_rule(rule).matched` ;
     - si `rules` combinées :
       - `and` : `all(eval_rule(r).matched for r in rules)` ;
       - `or` : `any(eval_rule(r).matched for r in rules)` ;
       - `xor` : `sum(1 for r in rules if eval_rule(r).matched) == 1` (exactement une règle vraie, cohérent avec la définition du OU exclusif unitaire).
     - Si `matched is True` :
       - `score += policy_rule.weight` (positif ou négatif) ;
       - si `policy_rule.stop is True`, `stopped_early = True` et l'évaluation de la politique s'interrompt immédiatement.
   - Classification brute du couple selon `decision_policy.thresholds` :
     - `score >= thresholds.match` → `PAIR_MATCH`
     - `thresholds.ambiguous <= score < thresholds.match` → `PAIR_AMBIGUOUS`
     - `score < thresholds.ambiguous` → `PAIR_NO_MATCH` (écarté pour ne pas alourdir les résultats stockés, seuls ses compteurs statistiques sont agrégés).

### 3.6. Étape 6 — Résolution globale, explicabilité et métriques (`engine/resolver.py`)

Une décision prise isolément sur un couple `(L_i, R_j)` ne suffit pas à garantir l'intégrité d'un rapprochement comptable ou bancaire : si l'opération bancaire `L_1` obtient `PAIR_MATCH` à la fois avec l'écriture `R_4` et l'écriture `R_9`, valider aveuglément les deux créerait un double rapprochement erroné.

`resolver.py` consolide donc l'ensemble des couples retenus (`PAIR_MATCH` et `PAIR_AMBIGUOUS`) à l'échelle globale du Run selon une **politique de cardinalité `1-à-1` stricte par défaut** :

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
    P["Couples évalués >= seuil ambiguous"]
    M{"Couple >= seuil match ?"}
    U{"L_i a un seul PAIR_MATCH ET R_j a un seul PAIR_MATCH ?"}
    FINAL_MATCH["Décision finale : MATCH (motif : DETERMINISTIC_MATCH)"]
    CONFLICT_AMB["Décision finale : AMBIGUOUS (motif : MULTIPLE_MATCH_CONFLICT)"]
    SCORE_AMB["Décision finale : AMBIGUOUS (motif : SCORE_IN_AMBIGUOUS_BAND)"]

    P --> M
    M -->|"Oui"| U
    M -->|"Non"| SCORE_AMB
    U -->|"Oui"| FINAL_MATCH
    U -->|"Non (collision à gauche ou à droite)"| CONFLICT_AMB
```

1. **Validation des `MATCH` bijectifs** : un couple `(L_i, R_j)` évalué `PAIR_MATCH` devient un **`MATCH`** définitif si et seulement si `L_i` n'a aucun autre `PAIR_MATCH` et `R_j` n'a aucun autre `PAIR_MATCH`. Tout `PAIR_AMBIGUOUS` résiduel impliquant `L_i` ou `R_j` déjà marié de façon certaine est écarté (ou conservé uniquement à titre informatif si demandé).
2. **Déclassement explicite des collisions** : si une ligne gauche possède $k > 1$ correspondances `PAIR_MATCH` (ou qu'une ligne droite est revendiquée par plusieurs lignes gauches), tous les couples en collision sont reclassés en **`AMBIGUOUS`** avec `reason = "MULTIPLE_MATCH_CONFLICT"`. Aucune décision arbitraire (ex. prendre le premier venu) n'est prise silencieusement.
3. **Recensement des non-rapprochés** :
   - Toute ligne gauche n'appartenant ni à `matches` ni à `ambiguous` est listée dans **`unmatched_left`**.
   - Toute ligne droite n'appartenant ni à `matches` ni à `ambiguous` est listée dans **`unmatched_right`**.
4. **Construction de la trace explicative (`explanation`)** :
   Chaque couple de `matches` et `ambiguous` transporte :
   - le `score` total obtenu et l'indicateur `stopped_early` ;
   - le motif de classification (`DETERMINISTIC_MATCH`, `SCORE_IN_AMBIGUOUS_BAND`, `MULTIPLE_MATCH_CONFLICT`) ;
   - la liste des étapes de `decision_policy` déclenchées (`weight_applied`) ;
   - le détail des règles évaluées (`rule_id`, `mapping_id`, `left_value`, `right_value`, `outcome: TRUE | FALSE | SKIPPED_NULL`).
5. **Calcul des indicateurs de synthèse (`summary`)** :
   Aligné sur la section `test_report` des modèles :
   - **`decision_distribution`** : `total_left`, `total_right`, `matched_pairs`, `ambiguous_pairs`, `ambiguous_left_rows`, `ambiguous_right_rows`, `unmatched_left_rows`, `unmatched_right_rows` ;
   - **`deterministic_coverage`** : ratio de lignes gauches et droites résolues de façon certaine (`MATCH`) par rapport au total des lignes soumises ;
   - **`rule_usage`** : pour chaque `rule.id`, nombre d'évaluations, nombre de succès (`TRUE`), d'échecs (`FALSE`) et de valeurs absentes (`SKIPPED_NULL`) ;
   - **`score_distribution`** : `min`, `max`, `mean` et répartition par tranches des couples évalués.

---

## 4. Persistance, Concurrence SQLite et Cycle de vie d'un Run

### 4.1. Modèle de données SQLite (`src/core/models/database/run.py`)

Afin de respecter la trajectoire de persistance de [01_Definitions.md](./01_Definitions.md) (conserver durablement l'historique léger des exécutions dès le MVP tout en pouvant purger ou rendre optionnelles les données réconciliées), le stockage est scindé en **deux tables** :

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
erDiagram
    MODEL_VERSIONS ||--o{ RUNS : "model_id, version"
    INPUTS ||--o{ RUNS : "left_input_id"
    INPUTS ||--o{ RUNS : "right_input_id"
    RUNS ||--o| RUN_PAYLOADS : "run_id (CASCADE)"

    RUNS {
        UUID id PK
        string model_id FK
        string model_version FK
        string model_status
        string input_mode "stored | inline"
        UUID left_input_id FK "nullable"
        UUID right_input_id FK "nullable"
        string status "PENDING | RUNNING | COMPLETED | FAILED"
        JSONB summary "nullable"
        JSONB error "nullable"
        datetime created_at
        datetime started_at "nullable"
        datetime completed_at "nullable"
    }

    RUN_PAYLOADS {
        UUID run_id PK,FK
        JSONB inline_inputs "nullable (purgé après run si stratégie NONE)"
        JSONB results "nullable (matches, ambiguous, unmatched)"
    }
```

**Pourquoi cette séparation `runs` / `run_payloads` ?**

- Les requêtes de supervision (`GET /run`, `GET /run/{id}`) ne lisent que la table `runs` : elles restent instantanées même lorsque les résultats dans `run_payloads.results` pèsent plusieurs mégaoctets de JSONB.
- Lors de l'introduction des stratégies de conservation de la V1 (`NONE`, `SELECTIVE`, `FULL` décrites dans [01_Definitions.md](./01_Definitions.md)), il suffit de vider ou filtrer `run_payloads` après export sans jamais perdre l'historique d'exécution et les métriques de fiabilité stockés dans `runs.summary`.

### 4.2. Machine à états du Run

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
stateDiagram-v2
    [*] --> PENDING : POST /run validé
    PENDING --> RUNNING : Claim atomique par le Worker
    RUNNING --> COMPLETED : Engine terminé avec succès
    RUNNING --> FAILED : Erreur de schéma, coercition, limite ou exception interne
    RUNNING --> PENDING : Reprise au redémarrage du Worker (crash conteneur)
    COMPLETED --> [*]
    FAILED --> [*]
```

- **`PENDING`** : la demande est syntaxiquement valide, la version du modèle existe et est exécutable, les entrées existent. Le run attend sa prise en charge.
- **`RUNNING`** : le worker a verrouillé le run, renseigné `started_at` et exécute `engine/`.
- **`COMPLETED`** : `summary` et `results` sont enregistrés dans une même transaction SQLite, `inline_inputs` éventuel est nettoyé, et `completed_at` est renseigné.
- **`FAILED`** : `error` contient un objet structuré (`{"stage": "loader", "code": "COERCION_ERROR", "message": "...", "details": {...}}`) et `completed_at` est renseigné.

### 4.3. Orchestration du Worker et concurrence SQLite

Dans le conteneur Core, [`supervisord.conf`](../src/core/supervisor/supervisord.conf) supervise déjà cinq processus distincts (`core`, `input`, `output`, `ai`, `conf`) partageant le même fichier SQLite `/data/concordia.db`. L'ajout du worker introduit des lectures et écritures concurrentes régulières.

**Trois mesures techniques garantissent la fiabilité sans introduire Redis ou RabbitMQ dès le MVP** :

1. **Activation du mode WAL sur SQLite** dans [`src/core/conf/database.py`](../src/core/conf/database.py) via l'écouteur d'événement `connect` existant :

   ```sql
   PRAGMA foreign_keys = ON;
   PRAGMA journal_mode = WAL;
   PRAGMA synchronous = NORMAL;
   PRAGMA busy_timeout = 5000;
   ```

   Le mode `WAL` (*Write-Ahead Logging*) autorise les lectures concurrentes par `api_core` et `api_output` pendant que `worker` ou `api_input` écrit, et `busy_timeout = 5000` évite les erreurs `OperationalError: database is locked` lors de deux écritures simultanées.
2. **Réservation atomique des Runs (`claim_next_pending`)** :
   Le worker récupère le plus ancien run `PENDING` via un `UPDATE ... WHERE id = (SELECT id FROM runs WHERE status = 'PENDING' ORDER BY created_at ASC LIMIT 1) AND status = 'PENDING' RETURNING id`. Cette instruction atomique empêche toute double exécution, même si plusieurs processus workers sont lancés en parallèle plus tard.
3. **Supervision et reprise sur incident** :
   - Un bloc `[program:worker]` est ajouté dans [`supervisord.conf`](../src/core/supervisor/supervisord.conf) (`autostart=true`, `autorestart=true`).
   - Au démarrage du processus worker (avant d'entrer dans sa boucle d'écoute), les runs orphelins restés à l'état `RUNNING` suite à un arrêt brutal du conteneur sont remis à `PENDING` (jusqu'à un nombre maximal de tentatives `attempt_count <= 2`, puis basculés en `FAILED`), ce qui est sûr puisque le moteur est pur et idempotent.

---

## 5. Contrats des APIs et Délivrance des Sorties

### 5.1. API Core (`:39000`) — Gestion contractuelle des Runs

Toutes les routes sont montées sous le préfixe `/run` dans `api_core` et protégées par le jeton standard (`verify_bearer_token`).

| Méthode & Route | Code HTTP | Rôle |
| --- | --- | --- |
| `POST /run` | `202 Accepted` (ou `200 OK` si `?wait=true` aboutit dans le délai) | Crée un nouveau run à partir d'UUIDs d'entrées ou de données JSON contractuelles. |
| `GET /run` | `200 OK` | Liste paginée des runs (filtres optionnels : `model_id`, `status`), sans charger les tableaux de résultats détaillés. |
| `GET /run/{run_id}` | `200 OK` | Retourne l'état du run, la version du modèle utilisée, les horodatages, le `summary` et l'objet `error` éventuel. |
| `GET /run/{run_id}/results` | `200 OK` (`409 Conflict` si non `COMPLETED`) | Retourne le résultat contractuel JSON complet (`matches`, `ambiguous`, `unmatched_left`, `unmatched_right`, `summary`). |

#### Exemple de requête `POST /run` (mode entrées pré-ingérées)

```json
{
  "model_id": "MOD-2611-BANK-ACCOUNT",
  "version": "1.0.0",
  "inputs": {
    "left_id": "2f9e5a6a-7b1c-4d2e-9a40-1b6d3c8e5f10",
    "right_id": "8c1d4e7f-3a2b-4c9d-8e11-5a7b9c2d4e60"
  }
}
```

#### Exemple de requête `POST /run` (mode JSON contractuel direct)

Conformément à [02_Architecture.md](./02_Architecture.md) et [10_cli.md](./interfaces/cli/10_cli.md), si l'appelant dispose déjà de données conformes, il contourne `api_input` (`:39270`) et appelle directement `:39000` :

```json
{
  "model_id": "MOD-2611-BANK-ACCOUNT",
  "sources": {
    "left": [
      {
        "operation_id": "OP-001",
        "booking_date": "2026-01-15",
        "value_date": "2026-01-14",
        "description": "VIR CLIENT DUPONT",
        "amount": 1250.0,
        "currency": "EUR",
        "counterparty": "DUPONT SAS",
        "reference": "FAC-2026-01"
      }
    ],
    "right": [
      {
        "entry_id": "EC-104",
        "date": "2026-01-14",
        "journal": "BQ",
        "account_code": 512000,
        "description": "Encaissement facture FAC-2026-01 DUPONT SAS",
        "debit": 0.0,
        "credit": 1250.0,
        "currency": "EUR",
        "reference": "FAC-2026-01"
      }
    ]
  }
}
```

> Lorsque `version` est omise, `ModelRepository` sélectionne automatiquement la version exécutable la plus élevée (selon l'ordre sémantique `Major.Minor.Patch`) parmi celles dont `status != 'DRAFT'` et `archived == False`.

#### Structure de la réponse `GET /run/{run_id}/results`

```json
{
  "run_id": "c4b1e890-12a4-4f88-93d1-71a0d2f5e901",
  "model": {
    "id": "MOD-2611-BANK-ACCOUNT",
    "version": "1.0.0",
    "status": "TEST"
  },
  "status": "COMPLETED",
  "summary": {
    "decision_distribution": {
      "total_left": 120,
      "total_right": 125,
      "matched_pairs": 112,
      "ambiguous_pairs": 5,
      "unmatched_left_rows": 4,
      "unmatched_right_rows": 9
    },
    "deterministic_coverage": {
      "left_rate": 0.9333,
      "right_rate": 0.896
    },
    "rule_usage": {
      "value_date_tolerance": {"evaluated": 340, "matched": 118, "skipped_null": 0}
    },
    "score_distribution": {
      "min": 0.0,
      "max": 100.0,
      "mean": 88.4
    }
  },
  "results": {
    "matches": [
      {
        "decision": "MATCH",
        "reason": "DETERMINISTIC_MATCH",
        "score": 100.0,
        "stopped_early": true,
        "left": {"index": 0, "data": {"operation_id": "OP-001", "amount": 1250.0}},
        "right": {"index": 0, "data": {"entry_id": "EC-104", "credit": 1250.0, "debit": 0.0}},
        "explanation": {
          "triggered_policy_steps": [0],
          "rules": [
            {
              "rule_id": "value_date_tolerance",
              "mapping_id": "date_from_value",
              "left_value": "2026-01-14",
              "right_value": "2026-01-14",
              "outcome": "TRUE"
            }
          ]
        }
      }
    ],
    "ambiguous": [],
    "unmatched_left": [],
    "unmatched_right": []
  }
}
```

### 5.2. API Output (`:39271`) — Formatage fichier et articulation avec la CLI

Le port `:39271` est dédié à la délivrance des résultats sous forme de fichiers (`CSV` ou `JSON`).

#### Choix du transport réseau avec la CLI

Lorsque Concordia tourne dans un conteneur Docker/Podman (voire sur un serveur distant), une connexion TCP initiée par le conteneur vers un port éphémère de la machine cliente est fréquemment bloquée par le NAT ou les pare-feux locaux. À l'inverse, le port `:39271` du conteneur est déjà exposé vers le client.

`api_output` expose donc une route de téléchargement avec attente intégrée (*long-polling*) :

- `GET /output/{run_id}?format=csv|json&wait_timeout=30`
  - Si le run est `PENDING` ou `RUNNING`, `api_output` attend jusqu'à `wait_timeout` secondes qu'il passe à `COMPLETED`.
  - S'il est `COMPLETED`, `api_output` diffuse la réponse (`StreamingResponse`) en `text/csv` ou `application/json`.
  - S'il est `FAILED`, `api_output` retourne `422 Unprocessable Entity` avec le détail de `run.error`.
  - Si le délai expire avant la fin du run, `api_output` retourne `202 Accepted` (permettant au client de relancer l'attente).

Cette conception permet de supporter **les deux modes d'invocation** de la [CLI](./interfaces/cli/10_cli.md) :

1. **Commande unique** (`concordia run <model_id> "<left>,<right>" --output file --csv`) : la CLI crée le run sur `:39000`, récupère `run_id`, puis télécharge le fichier final sur `:39271/output/{run_id}?format=csv`.
2. **Pipeline découplé avec `concordia ports output ./result.csv --timeout 30`** : la commande `ports output` ouvre un petit écouteur local sur la machine CLI (par défaut `:49271`) auquel `concordia run` transmet le `run_id` (ou le flux récupéré depuis `:39271`), préservant exactement l'ergonomie shell documentée dans [10_cli.md](./interfaces/cli/10_cli.md) sans exiger que le conteneur serveur connaisse l'IP privée du client.

#### Schéma tabulaire unifié pour l'export CSV

Un fichier CSV étant plat, l'export `--csv` regroupe l'ensemble du bilan de rapprochement dans une table unique structurée ainsi :

| Colonne | Description |
| --- | --- |
| `decision` | `MATCH`, `AMBIGUOUS`, `UNMATCHED_LEFT` ou `UNMATCHED_RIGHT` |
| `reason` | Motif précis (`DETERMINISTIC_MATCH`, `MULTIPLE_MATCH_CONFLICT`, `SCORE_IN_AMBIGUOUS_BAND`, `NO_CANDIDATE_ABOVE_THRESHOLD`) |
| `score` | Score numérique calculé (vide pour `UNMATCHED_*`) |
| `matched_rules` | Identifiants des règles vérifiées séparés par `;` |
| `left_index` | Index de la ligne source gauche (vide pour `UNMATCHED_RIGHT`) |
| `right_index` | Index de la ligne source droite (vide pour `UNMATCHED_LEFT`) |
| `left_<field>` | Valeurs d'origine des colonnes déclarées dans `sources.left.fields` |
| `right_<field>` | Valeurs d'origine des colonnes déclarées dans `sources.right.fields` |

---

## 6. Organisation cible des modules dans `src/core/`

```text
src/core/
├── api_core/
│   ├── main.py                  # Montage de model_router et run_router
│   ├── model.py                 # Routes existantes /model
│   └── run.py                   # POST /run, GET /run, GET /run/{id}, GET /run/{id}/results
├── api_output/
│   ├── main.py                  # Montage de output_router
│   └── output.py                # GET /output/{run_id} + sérialisation CSV / JSON
├── conf/
│   └── database.py              # Activation PRAGMA journal_mode=WAL & busy_timeout
├── engine/                      # Moteur déterministe pur (aucun import FastAPI / SQLAlchemy)
│   ├── __init__.py              # Point d'entrée public execute_reconciliation(...)
│   ├── types.py                 # IndexedRow, RuleOutcome, PairEvaluation, EngineReport
│   ├── validator.py             # Validation d'exécutabilité du ModelDocument
│   ├── loader.py                # Indexation des lignes et coercition selon SourceField
│   ├── transformer.py           # Exécution des pipelines unaires et n-aires
│   ├── candidates.py            # Protocole CandidateGenerator + InMemoryCandidateGenerator
│   ├── evaluator.py             # Évaluation paresseuse mémoïsée des règles & DecisionPolicy
│   └── resolver.py              # Résolution 1-à-1, détection des conflits & calcul summary
├── functions/
│   ├── personalized_loader.py   # Chargement sécurisé du module personalized (config.yml)
│   ├── rules/
│   │   └── __init__.py          # Ajout de NumericalRules et du registre unifié MAPPER
│   └── transformation/
│       └── __init__.py          # Registre MAPPER existant
├── models/
│   ├── contracts/
│   │   └── run.py               # Contrats Pydantic : RunCreateRequest, RunResponse, RunResults...
│   └── database/
│       └── run.py               # Tables SQLAlchemy : Run (runs) et RunPayload (run_payloads)
├── repositories/
│   ├── input.py                 # Ajout de get_by_id(input_id)
│   ├── model.py                 # Ajout de get_version(model_id, version=None)
│   └── run.py                   # RunRepository (create, claim_next_pending, complete, fail, get)
├── supervisor/
│   └── supervisord.conf         # Ajout de [program:worker]
└── worker/
    ├── __init__.py
    ├── main.py                  # Boucle du démon worker + reprise des runs interrompus
    └── start-worker.sh          # Script de lancement supervisord
```

---

## 7. Écarts identifiés avec l'existant et plan de mise en œuvre

L'inspection du code actuel met en évidence quelques raccords précis à réaliser pour brancher cette architecture :

1. **Registre unifié des règles (`src/core/functions/rules/__init__.py`)** :
   - [`functions/transformation/__init__.py`](../src/core/functions/transformation/__init__.py) expose déjà un dictionnaire `MAPPER`, mais [`functions/rules/__init__.py`](../src/core/functions/rules/__init__.py) n'exporte pas encore [`Numerical`](../src/core/functions/rules/numerical.py) et ne définit pas la table de correspondance entre les noms d'opérations YAML (`equal`, `not_equal`, `contains`, `starts_with`, `ends_with`, `string_similarity`, `regex_match`, `numeric_less`, `numeric_greater`, `numeric_tolerance`, `date_tolerance`, `date_before`, `date_after`, `or`, `and`, `xor`) et les classes/méthodes Python correspondantes (ainsi que l'adaptation des noms d'arguments réservés comme `type` → `type_`).
2. **Méthodes de lecture dans les dépôts existants** :
   - [`InputRepository`](../src/core/repositories/input.py) ne propose actuellement que `add()` et `commit()` ; il faut lui ajouter `get_by_id(input_id: UUID) -> DBBronze | None`.
   - [`ModelRepository`](../src/core/repositories/model.py) propose `create()` et `list_models()` ; il faut lui ajouter la résolution d'une version précise ou de la dernière version exécutable reconstituée en [`ModelDocument`](../src/core/models/contracts/model.py) via `ModelVersion.to_document()`.
3. **Initialisation du schéma SQLite au démarrage (`lifespan`)** :
   - Les fonctions `lifespan` de [`api_core/main.py`](../src/core/api_core/main.py) et [`api_output/main.py`](../src/core/api_output/main.py) sont actuellement des squelettes (`yield`). Elles devront s'assurer que les tables (`models`, `model_versions`, `inputs`, `runs`, `run_payloads`) sont créées au démarrage du conteneur.
4. **Mise en cohérence du modèle d'exemple [`generated/model.yml`](../generated/model.yml)** :
   - Comme relevé dans [04_ArchitectureRun.md](./04_ArchitectureRun.md), cet exemple est en statut `DRAFT`, référence un champ droit `amount` inexistant avant sa création, utilise `numeric_less_or_equal` (au lieu de `numeric_less` avec `equal_allowed: true`) et des identifiants `regle_A..D` absents de `rules`. Un modèle de référence valide en statut `TEST` pourra être fourni pour les tests de bout en bout sur [`generated/reconciliation/`](../generated/reconciliation/).

### Découpage incrémental recommandé pour l'implémentation

| Jalon | Périmètre | Validation associée |
| --- | --- | --- |
| **Jalon 1 — Registres & Moteur pur (`engine/`)** | Harmonisation de `functions/rules/MAPPER`, implémentation des 6 étapes de `engine/` en pur Python, sans API ni base de données. | Tests unitaires `pytest` sur chaque étape + test de rapprochement complet en mémoire sur opérations bancaires / écritures comptables. |
| **Jalon 2 — Persistance & Worker (`runs` + `worker/`)** | Activation SQLite WAL, contrats Pydantic dans `models/contracts/run.py`, tables SQLAlchemy `runs` / `run_payloads`, `RunRepository` et boucle `worker`. | Tests d'intégration du cycle `PENDING` → `RUNNING` → `COMPLETED` / `FAILED` et de la concurrence de réservation. |
| **Jalon 3 — Exposition API (`:39000` & `:39271`)** | Routes `/run` dans `api_core` (modes `inputs` et `sources`, option `?wait=true`) et route `/output/{run_id}` (JSON & CSV) dans `api_output`. | Tests d'API FastAPI (`TestClient`) couvrant les cas nominaux et les codes d'erreur (`404`, `409`, `422`). |
| **Jalon 4 — Commandes CLI (`concordia run` & `ports output`)** | Implémentation des commandes CLI documentées dans [10_cli.md](./interfaces/cli/10_cli.md) connectées à `:39000` et `:39271`. | Tests CLI de bout en bout sur instance conteneurisée. |
