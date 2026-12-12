# Architectures d'exécution d'un Run — propositions complémentaires

Ce document propose trois architectures pour exécuter un **modèle de rapprochement** Concordia : ingestion d'un jeu gauche et d'un jeu droit, puis recherche des rapprochements selon le modèle. Il complète [04_ArchitectureRun.md](./04_ArchitectureRun.md) et [04_ArchitectureRunGemini.md](./04_ArchitectureRunGemini.md) avec un angle différent : **où vit l'état intermédiaire du run et sous quelle forme le modèle est exécuté**.

Ces architectures sont des **propositions**. Aucune n'est implémentée à ce jour.

## 0. Constat de départ

### Ce qui existe

| Brique | Emplacement | Ce qu'elle apporte au run |
| --- | --- | --- |
| Contrat de modèle | [model.py](../src/core/models/contracts/model.py) | Validation structurelle : champs connus, références mapping → règle → politique. |
| Ingestion | [input.py](../src/core/repositories/input.py), [normalize.py](../src/core/functions/normalize.py) | Conversion CSV/JSON/XLSX en `Dataset = list[dict[str, Scalar]]`, stocké en JSONB dans `inputs`, dédoublonné par SHA-256. |
| Transformations | [transformation/\_\_init\_\_.py](../src/core/functions/transformation/__init__.py) | Registre `MAPPER` nom → classe/méthode. |
| Règles | [rules/](../src/core/functions/rules/) | Classes `General`, `Stringal`, `Numerical`, `Datal`, `Booleal`, renvoyant des booléens. |
| Contrat de run | [run.py](../src/core/models/contracts/run.py) | Fichier vide. |

### Ce qui manque pour exécuter un modèle

1. **Un registre des règles**, équivalent à `MAPPER` : le nom `date_tolerance` du YAML doit être résolu vers `Datal.tolerance`.
2. **Un typage des lignes** : le CSV produit uniquement des chaînes. Les types déclarés dans `sources.*.fields` doivent être appliqués avant les transformations.
3. **Une validation d'exécutabilité**, plus stricte que la validation structurelle : opérations connues, paramètres valides, statut du modèle utilisable (`TEST`, `SURVEY`, `AUTONOMOUS`), champs des sources présents dans les données.
4. **Une stratégie de cardinalité** : un-à-un, un-à-plusieurs, plusieurs-à-un.
5. **Un lien run → entrées** indépendant de la colonne mutable `inputs.side`.

### Le jeu d'essai

Les fichiers de [generated/reconciliation/](../generated/reconciliation/) servent de fil conducteur :

- gauche : [bank_transactions.csv](../generated/reconciliation/bank_transactions.csv) — environ 150 opérations bancaires (`amount` signé) ;
- droite : [accounting_entries.csv](../generated/reconciliation/accounting_entries.csv) — environ 170 écritures (`debit`/`credit`).

Le [générateur](../tools/generate_reconciliation_data.py) produit les scénarios `standard`, `libelle_date`, `frais`, `fractionne`, `groupe`, `sans_comptabilite` et `doublon`. Deux d'entre eux structurent le choix d'architecture :

- `fractionne` et `groupe` exigent des rapprochements **un-à-plusieurs** ou **plusieurs-à-un** ; une évaluation purement par paires ne suffit pas ;
- `frais` et `libelle_date` exigent des **tolérances** de montant, de date et de libellé, ce qui rend la recherche de candidats non triviale.

À ce volume, le produit cartésien représente environ 25 000 paires : toutes les architectures ci-dessous le traitent sans difficulté. Les différences portent sur la **traçabilité**, l'**évolutivité** et le **coût de mise en œuvre**.

### Pipeline logique commun

Quelle que soit l'architecture, le run suit les mêmes étapes logiques :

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
    freeze[1. Figer modèle + entrées]
    compile[2. Compiler le modèle]
    type[3. Typer les lignes]
    transfo[4. Transformations]
    block[5. Candidats]
    score[6. Règles + politique]
    assign[7. Affectation]
    publish[8. Publication]
    freeze --> compile --> type --> transfo --> block --> score --> assign --> publish
```

L'étape 2, **compiler le modèle**, est centrale dans les trois propositions : le `ModelDocument` est transformé une seule fois en un `ExecutionPlan` dont toutes les opérations sont résolues vers des fonctions Python et dont les paramètres sont validés. Une erreur de modèle est alors détectée avant de lire la première ligne.

---

## Architecture A — Moteur fonctionnel embarqué, run synchrone

### Principe de A

Le run est **une fonction pure** : `run(plan, left, right) -> RunResult`. Elle est appelée directement par une route de l'API Core (`:39000`). Aucun état intermédiaire n'est persisté ; seul un **résumé** du run est historisé, conformément au niveau MVP de [01_Definitions.md](./01_Definitions.md), où l'historique des exécutions est prévu sans persistance des données réconciliées.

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
    cli[CLI / GUI]
    subgraph core[API Core :39000]
        route[POST /run]
        compiler[Compilateur]
        engine[Moteur pur]
    end
    db[(SQLite : models, inputs, runs)]
    out[API Output :39271]
    cli -->|model_id, version, left_id, right_id| route
    route --> db
    db -->|ModelDocument + 2 Datasets| compiler
    compiler -->|ExecutionPlan| engine
    engine -->|RunResult| route
    route -->|résumé| db
    route -->|fichier demandé| out
    route -->|JSON| cli
```

### Découpage du code de A

```text
src/core/engine/
├── plan.py         # ExecutionPlan, ResolvedTransformation, ResolvedRule
├── compiler.py     # ModelDocument -> ExecutionPlan, validation d'exécutabilité
├── registry.py     # registre des règles, symétrique de MAPPER
├── typing.py       # application des types déclarés dans sources.*.fields
├── transform.py    # application des pipelines unaires et n-aires
├── candidates.py   # stratégie de génération des paires
├── scoring.py      # évaluation des règles et de la decision_policy
├── assign.py       # résolution des conflits de cardinalité
└── run.py          # orchestration pure : run(plan, left, right) -> RunResult
```

Le moteur n'importe ni FastAPI ni SQLAlchemy. Il est donc testable avec pytest sur des listes de dictionnaires, et réutilisable par les architectures B et C.

### Déroulement de A

1. La route charge la version du modèle et les deux entrées par leur identifiant ; le côté est donné par la requête, pas par `inputs.side`.
2. Le compilateur produit l'`ExecutionPlan` ou une erreur `422` listant toutes les anomalies.
3. Le moteur type, transforme, puis évalue **toutes les paires** (produit cartésien), ce qui est acceptable à ce volume.
4. Pour chaque paire, chaque règle produit un booléen ; la `decision_policy` est appliquée dans l'ordre déclaré, avec `stop` et `weight`, puis les seuils `match`/`ambiguous`.
5. L'affectation applique une stratégie **un-à-un gloutonne** : meilleur score d'abord ; une ligne déjà affectée n'est plus disponible ; les égalités de score donnent `AMBIGUOUS`.
6. Le résultat est renvoyé en JSON ou transmis à `:39271` pour export CSV/JSON.

### Forme du résultat de A

```yaml
run:
  id: "uuid"
  model: { id: "MOD-2611-BANK-ACCOUNT", version: "1.0.0" }
  inputs: { left: "uuid-left", right: "uuid-right" }
  summary: { match: 112, ambiguous: 9, no_match_left: 29, no_match_right: 49 }
decisions:
  - left: "BNK-000015"
    right: ["ACC-000019"]
    decision: MATCH
    score: 100
    trace:
      - { policy_index: 0, rules: [value_date_tolerance, amount_match], result: true, weight: 100, stop: true }
```

### Bilan de A

| Critère | Évaluation |
| --- | --- |
| Effort initial | Faible : un module et une route. |
| Traçabilité | Résumé et trace dans la réponse ; aucune donnée intermédiaire conservée. |
| Volumétrie | Bornée par la mémoire et le délai HTTP. |
| Cardinalité | Un-à-un seulement ; `fractionne` et `groupe` restent en `NO_MATCH` ou `AMBIGUOUS`. |
| Reprise | Aucune : le run est relancé en entier. |

**Usage recommandé** : V0 de la [TODO](../TODO) et commande `concordia run` avec `--output stdout`. C'est la base minimale nécessaire aux deux architectures suivantes.

---

## Architecture B — Run par étapes avec artefacts persistés et worker dédié

### Principe de B

Le run devient une **machine à états** exécutée par un processus `supervisord` dédié. Chaque étape du pipeline produit un **artefact** persisté en SQLite et référencé par le run. Une étape peut donc être rejouée, inspectée ou reprise sans recalculer les précédentes.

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
    cli[CLI / GUI]
    core[API Core :39000]
    subgraph sqlite["SQLite WAL"]
        runs[runs]
        stages[run_stages]
        artifacts[run_artifacts]
    end
    worker[Worker run - supervisord]
    engine[Moteur pur de A]
    out[API Output :39271]
    cli -->|POST /run| core
    core -->|PENDING| runs
    worker -->|réclame un run| runs
    worker --> engine
    engine -->|artefact par étape| artifacts
    worker --> stages
    cli -->|GET /run/id| core
    core --> runs
    core -->|export| out
```

### Étapes et artefacts de B

| Étape | Entrée | Artefact produit | Rejouable seule |
| --- | --- | --- | --- |
| `FROZEN` | identifiants du modèle et des entrées | copie du `ModelDocument` et des SHA-256 des entrées | — |
| `COMPILED` | modèle figé | `ExecutionPlan` sérialisé | Oui |
| `PREPARED` | plan + entrées | lignes typées et transformées, par côté | Oui |
| `CANDIDATES` | lignes préparées | paires candidates et clé de blocage | Oui |
| `SCORED` | candidats | résultat de chaque règle et score par paire | Oui |
| `ASSIGNED` | scores | décisions finales et groupes | Oui |
| `PUBLISHED` | décisions | fichier ou payload remis à `:39271` | Oui |

Le cycle de vie global reste simple : `PENDING → RUNNING → COMPLETED | FAILED | CANCELLED`. Le détail par étape est porté par `run_stages`, avec horodatage, durée, nombre de lignes et message d'erreur.

### Schéma de données envisagé pour B

```mermaid
---
config:
  theme: base
  themeVariables:
    primaryColor: "#f5f5f5"
    primaryTextColor: "#1b2a41"
    primaryBorderColor: "#00b4c6"
    lineColor: "#00b4c6"
---
erDiagram
    model_versions ||--o{ runs : "exécutée par"
    inputs ||--o{ runs : "left_input_id"
    inputs ||--o{ runs : "right_input_id"
    runs ||--o{ run_stages : "progresse par"
    run_stages ||--o| run_artifacts : "produit"
    runs ||--o{ run_decisions : "aboutit à"

    runs {
        uuid id PK
        string model_id FK
        string model_version FK
        uuid left_input_id FK
        uuid right_input_id FK
        string status
        string retention
        datetime created_at
    }
    run_stages {
        uuid run_id FK
        string stage
        string status
        int rows
        float duration_ms
        string error
    }
    run_artifacts {
        uuid run_id FK
        string stage
        jsonb payload
        string sha256
    }
    run_decisions {
        uuid run_id FK
        jsonb left_keys
        jsonb right_keys
        string decision
        float score
        jsonb trace
    }
```

La colonne `retention` porte la stratégie de [01_Definitions.md](./01_Definitions.md) : `NONE`, `SELECTIVE` ou `FULL`. Avec `NONE`, les artefacts sont supprimés à la publication et seuls `runs`, `run_stages` et un résumé sont conservés. Avec `FULL`, tout est gardé pour l'audit ou la phase `SURVEY`.

### File d'exécution de B

SQLite suffit comme file pour un conteneur unique :

- le worker réclame un run par une mise à jour conditionnelle `UPDATE runs SET status='RUNNING', worker=? WHERE id=? AND status='PENDING'` ;
- le mode WAL permet aux API de lire pendant l'écriture du worker ;
- au démarrage, le worker remet en `PENDING` les runs restés `RUNNING` sans battement de cœur récent ;
- un seul worker en MVP évite toute concurrence d'écriture ; la parallélisation viendra plus tard.

Le worker s'ajoute à [supervisord.conf](../src/core/supervisor/supervisord.conf) comme les APIs existantes.

### Cardinalité dans B

L'étape `ASSIGNED` étant isolée, elle peut porter des stratégies plus riches que l'affectation gloutonne :

- **un-à-un optimal** : affectation maximisant le score total, par exemple avec l'algorithme hongrois ;
- **regroupement** : pour les lignes restées sans correspondance, recherche de sous-ensembles d'un côté dont la somme des montants égale une ligne de l'autre, bornée par une fenêtre de dates et une taille maximale de groupe. Cela couvre `fractionne` et `groupe`.

Ces stratégies devraient être **déclarées dans le modèle**, par exemple dans une section `assignment` à ajouter au contrat, plutôt que codées en dur.

### Bilan de B

| Critère | Évaluation |
| --- | --- |
| Effort initial | Moyen : tables, worker, routes de suivi. |
| Traçabilité | Forte : chaque étape est inspectable et datée. |
| Volumétrie | Moyenne : bornée par SQLite et un worker unique. |
| Cardinalité | Extensible, car l'affectation est une étape séparée. |
| Reprise | Par étape, depuis le dernier artefact valide. |
| Phase `TEST` | Rejouer `SCORED` et `ASSIGNED` avec une nouvelle version du modèle sans repréparer les données, si les transformations sont identiques. |

**Usage recommandé** : MVP orienté usage réel et support du cycle `TEST → SURVEY`. Le stockage d'artefacts prépare également l'assistance IA (`:39272`) : elle pourra lire les paires `AMBIGUOUS` et leurs traces sans accéder aux données brutes complètes.

---

## Architecture C — Compilation du modèle en plan de requêtes colonnaires

### Principe de C

Le modèle n'est plus interprété ligne par ligne, mais **compilé en un plan d'exécution colonnaire**. Les deux jeux sont chargés dans un moteur analytique embarqué, comme DuckDB ou Polars. Les transformations, la génération de candidats et les règles simples deviennent des expressions vectorisées ; seules les opérations non traduisibles, comme les fonctions `personalized` ou certaines similarités, restent en Python.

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
flowchart TB
    model[ModelDocument]
    compiler[Compilateur]
    subgraph plan[Plan d'exécution]
        native[Opérations natives : cast, strip, lower, add, subtract, equal, date_tolerance, numeric_tolerance]
        udf[Opérations Python : personalized, string_similarity, remove_accents]
    end
    subgraph engine[Moteur colonnaire embarqué]
        L[Table left]
        R[Table right]
        J[Jointure par bandes : devise et fenêtre de dates]
        S[Colonnes de règles puis score]
    end
    assign[Affectation Python]
    model --> compiler --> plan
    native --> engine
    udf -->|fonctions définies par l'utilisateur| engine
    L --> J
    R --> J
    J --> S --> assign
```

### Recherche de candidats dérivée du modèle

Le compilateur analyse les règles **positives et nécessaires** pour en déduire un blocage sûr :

| Règle du modèle | Prédicat de jointure dérivé |
| --- | --- |
| `equal` sur `currency` | `L.currency = R.currency` |
| `date_tolerance` avec `days: 3` | `R.date BETWEEN L.value_date - 3 AND L.value_date + 3` |
| `numeric_tolerance` absolue | `abs(L.amount - R.amount_normalized) <= value` |
| `string_similarity` | aucun prédicat : évaluée après jointure |

Une règle ne peut servir au blocage que si **aucun chemin de la politique ne peut atteindre `match` sans elle**. Dans le cas contraire, filtrer sur cette règle exclurait des correspondances valides. Cette analyse se fait par une simulation statique de la `decision_policy` : calcul du score maximal atteignable lorsque la règle est fausse. Si ce score reste supérieur ou égal à `ambiguous`, la règle n'est pas utilisée comme filtre.

### Correspondance avec l'existant dans C

- Le registre `MAPPER` est enrichi d'une seconde implémentation par opération : `python` pour A et B, et `expr` pour C. Les tests vérifient l'**équivalence** des deux implémentations sur les mêmes entrées.
- Les arrondis `TRUNCATE|CEILING|FLOOR` et le type `decimal` doivent être reproduits exactement. C'est le point de vigilance principal, car les moteurs colonnaires utilisent souvent des flottants par défaut.
- Le stockage `inputs.data` en JSONB peut être lu directement ; aucune migration n'est obligatoire.

### Bilan de C

| Critère | Évaluation |
| --- | --- |
| Effort initial | Élevé : compilateur, double implémentation et tests d'équivalence. |
| Traçabilité | Bonne si les colonnes de règles sont conservées ; la trace `stop` doit être reconstruite. |
| Volumétrie | Forte : de centaines de milliers à plusieurs millions de lignes sur une seule machine. |
| Cardinalité | Affectation en Python après réduction des candidats. |
| Dépendances | Nouvelle dépendance analytique dans [requirements.txt](../src/core/requirements.txt). |
| Risque | Divergence sémantique entre les implémentations Python et colonnaire. |

**Usage recommandé** : V1 ou SaaS, une fois les volumes réels mesurés. C peut s'insérer **à l'intérieur** de B, en remplaçant les étapes `PREPARED`, `CANDIDATES` et `SCORED` sans changer le cycle de vie du run.

---

## Comparaison

| Critère | A. Moteur synchrone | B. Étapes + worker | C. Plan colonnaire |
| --- | --- | --- | --- |
| Effort | Faible | Moyen | Élevé |
| Exécution | Requête HTTP | Asynchrone | Asynchrone, au sein de B |
| État intermédiaire | Aucun | Artefacts SQLite par étape | Tables colonnaires temporaires |
| Candidats | Produit cartésien | Blocage simple déclaré | Blocage dérivé du modèle |
| Cardinalité | Un-à-un glouton | Un-à-un optimal et groupes | Comme B |
| Reprise | Non | Par étape | Par étape, si inclus dans B |
| Scénarios couverts | `standard`, `libelle_date`, `frais`, `sans_comptabilite` | + `fractionne`, `groupe`, `doublon` | Comme B |
| Persistance alignée sur | MVP | MVP → V1 | V1 → SaaS |

## Trajectoire proposée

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
    A[A : moteur pur + route synchrone]
    B[B : worker, étapes, artefacts]
    C[C : étapes colonnaires]
    A -->|le moteur est réutilisé tel quel| B
    B -->|remplacement des étapes PREPARED à SCORED| C
```

1. **Construire A** : moteur pur, compilateur et registre des règles. C'est le socle obligatoire.
2. **Envelopper A dans B** dès que le suivi, la reprise ou les groupes deviennent nécessaires.
3. **Introduire C** dans B seulement après mesure, avec des tests d'équivalence contre le moteur Python de A.

## Décisions à prendre

- **Cardinalité** : un-à-un uniquement au MVP, ou support immédiat des groupes ? Faut-il ajouter une section `assignment` au contrat de modèle ?
- **Valeurs absentes** : une règle évaluée sur `null` vaut-elle `false`, ou est-elle **neutre**, c'est-à-dire sans poids appliqué ? Par exemple, `reference` est vide pour les frais bancaires du jeu d'essai.
- **Erreurs de règle** : une date invalide sur une ligne doit-elle faire échouer le run, ou marquer seulement la ligne en erreur ?
- **Statut du modèle** : un modèle `DRAFT` peut-il être exécuté en `--dry-run` pour la mise au point ?
- **Rétention** : quelle stratégie par défaut entre `NONE`, `SELECTIVE` et `FULL` ?
- **Côtés** : faut-il retirer `side` de la table `inputs` et le porter uniquement par le run ?

## Prérequis sur le modèle d'exemple

Le [modèle d'exemple](../generated/model.yml) ne peut pas être exécuté en l'état, quelle que soit l'architecture choisie :

- statut `DRAFT` ;
- transformation sur un champ droit `amount` absent des sources ;
- politique faisant référence à `regle_A` … `regle_D`, non déclarées ;
- opération `numeric_less_or_equal` inconnue, alors que la forme documentée est `numeric_less` avec `equal_allowed: true` ;
- `replace` appelé avec `pattern`/`replacement`, qui sont les paramètres de `regex_replace` ;
- aucune règle sur `currency` ni `reference`, alors que les mappings existent.

La validation d'exécutabilité du compilateur, commune aux trois architectures, doit détecter et signaler ces anomalies avant le run.
