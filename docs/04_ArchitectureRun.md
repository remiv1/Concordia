# Architectures d'exécution des modèles de rapprochement

Ce document présente trois architectures possibles pour utiliser un modèle de rapprochement, depuis l'ingestion de deux jeux de données jusqu'à la recherche de correspondances et la production des résultats. Il concerne les modèles métier de Concordia, et non les modèles d'intelligence artificielle.

## Point de départ

Concordia dispose notamment :

- d'un [contrat de modèle](../src/core/models/contracts/model.py) décrivant les sources, transformations, mappings, règles et politiques de décision ;
- d'une [API de gestion des modèles](../src/core/api_core/model.py) permettant leur création, leur validation et leur consultation ;
- d'une [API d'ingestion](../src/core/api_input/input.py) qui accepte des données CSV, JSON ou XLSX et stocke les données converties.

La préparation Bronze → Silver, le moteur en mémoire et l'exécution asynchrone persistée sont disponibles dans le Core. Les variantes d'architecture ci-dessous décrivent aussi des évolutions non implémentées.

Pour les illustrer, la source gauche contient des opérations bancaires et la source droite des écritures comptables. Le modèle décrit notamment comment calculer un montant comptable comparable, quels champs comparer et comment interpréter les résultats.

## Préparation Bronze → Silver

L'API Core propose `POST /run/transform` avec `model_id`, `model_version`, `left` et `right`. Chaque côté contient soit `bronze_id`, soit `data`, une liste JSON de dictionnaires plats. Les données directes sont d'abord enregistrées en Bronze ; leur SHA-256 est calculé sur leur JSON canonique (clés triées, sans espaces). Une entrée de même empreinte est réutilisée. Les fichiers précédemment ingérés conservent leur empreinte source : un contenu équivalent ne garantit donc pas la même empreinte.

Les transformations du modèle sont appliquées dans l'ordre, indépendamment pour chaque côté, sans modifier Bronze. Les types ne sont pas convertis implicitement : utiliser `cast`. Les résultats `Decimal` sont conservés comme chaînes, et les dates au format ISO. Pour les transformations n-aires, `values` désigne les champs à transformer individuellement, `value` le champ utilisé comme valeur principale et les autres paramètres correspondant à des noms de `inputs` désignent ces champs. Le dernier élément du pipeline doit produire une valeur unique.

En cas de succès, la réponse `201` contient pour chaque côté `bronze_id`, `silver_id` et `data`. Les deux Silver sont enregistrés ensemble et référencent la version du modèle. En cas d'échec de transformation, aucun Silver n'est enregistré : la réponse `422` porte le code `transformation_failed`, le message d'erreur et les deux UUID `left_bronze_id` et `right_bronze_id` des Bronze conservés. Une erreur de persistance Silver retourne ces mêmes UUID avec le code `silver_persistence_failed`. Une erreur avant la persistance des deux Bronze annule les créations de cette étape.

`DELETE /run/bronze/{bronze_id}` supprime explicitement Bronze et met à `null` les références Silver associées ; `DELETE /run/silver/{silver_id}` supprime explicitement Silver. La version d'un modèle référencée par Silver ne peut pas être supprimée. Le côté du run est porté par Silver et ne dépend pas du côté mutable associé à Bronze.

Les tables `bronze` et `silver` sont créées au démarrage sur une nouvelle base. Aucune migration des anciennes bases `inputs` n'est prévue à ce stade de développement.

## Rapprochement Silver → décisions

Le worker Core utilise le moteur en mémoire pour évaluer deux jeux Silver, puis persiste ses décisions. Les paires utilisent `decision_policy`. Un modèle peut en plus déclarer `grouping`, avec ses propres seuils et règles de décision :

```yaml
grouping:
  shapes: ["1-N", "N-1", "N-M"]
  max_left_size: 2
  max_right_size: 2
  left:
    unites: sum
  right:
    quantite: sum
  decision_policy:
    rules:
      - rule: quantites_egales
        weight: 85
    thresholds:
      match: 85
      ambiguous: 65
```

Les champs `unites` et `quantite` et la règle `quantites_egales` sont des exemples définis par le modèle. `N` et `M` désignent au moins deux lignes. Pour chaque côté susceptible de contenir plusieurs lignes, tout champ lu par une règle de groupe doit déclarer une agrégation ; seule la somme décimale est disponible. Sur un côté à une seule ligne, la valeur de cette ligne est utilisée telle qu'elle serait pour une paire.

- Une valeur absente, nulle ou vide rend la règle non évaluable. Ce résultat et les champs concernés sont tracés ; la règle compte comme fausse pour `and`, `or` et `xor`. `xor` exige exactement une règle vraie. Zéro et `false` ne sont pas des valeurs manquantes.
- Les conditions vraies ajoutent leur poids, dans l'ordre déclaré ; `stop` n'agit qu'après l'ajout du poids d'une condition vraie. Les seuils sont inclusifs. Un candidat sous le seuil `ambiguous` n'est pas retourné.
- Si plusieurs candidats atteignent leur seuil de confirmation et partagent une ligne, ils deviennent tous ambigus, même si leurs scores diffèrent. Un candidat déjà sous le seuil de confirmation reste visible sans bloquer un match.
- Le moteur compte les paires et groupes avant de les évaluer. Il refuse l'ensemble si la limite de candidats est dépassée ; il ne renvoie pas de résultat partiel. Les décisions identifient les lignes par leur position dans chaque jeu Silver, à partir de 1.

## API des runs asynchrones

- `POST /run` reçoit `model_id`, `left_bronze_id`, `right_bronze_id` et, facultativement, `model_version`. Sans version explicite, le Core sélectionne la dernière version non archivée. Une référence inconnue ou l'absence de version non archivée lors d'une sélection automatique donne `404`. Sinon, le Core fige le document et le numéro de version dans le run, puis répond `202 Accepted` avec l'identifiant, la version choisie, le statut `pending` et l'en-tête `Location: /run/{id}`.
- `GET /run/{id}` retourne l'état, les références Bronze et Silver et, en cas d'échec, un objet `error` avec `code` et `message`. Un run inconnu donne `404`.
- `GET /run/{id}/results` retourne `decisions`, `matches` et `ambiguous` pour un run `completed`. Chaque décision contient les positions Silver, le score décimal sous forme de chaîne, le statut, le motif et la trace des règles. La route répond `409` tant que le run n'est pas `completed`, y compris en cas d'échec, et `404` pour un identifiant inconnu.

SQLite sert de file persistante. Supervisor lance un seul worker, distinct des processus HTTP. Le worker passe un run de `pending` à `running`, utilise le même instantané du modèle pour préparer Silver et rapprocher les données, puis publie les deux Silver, les décisions et `completed` dans une même transaction. Une erreur de traitement est enregistrée avec le statut `failed`. Au redémarrage du worker, les `running` sont marqués `failed` avec le code `interrupted` ; les `pending` restent dans la file. Une nouvelle soumission crée un nouvel identifiant et capture la définition alors en vigueur.

Un run protège ses références Bronze, Silver et la version du modèle contre la suppression. Les routes de suppression Bronze ou Silver répondent `409` pour ces jeux. Le comportement de `POST /run/transform` reste inchangé.

## 1. Exécution directe en mémoire

Les deux jeux de données et une version du modèle sont transmis pour une exécution unique. Le Core prépare les données et calcule les rapprochements dans le même processus.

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
    L[Fichier gauche] --> I[Ingestion et conversion]
    R[Fichier droit] --> I
    M[Version du modèle] --> V[Validation]
    I --> V
    V --> T[Transformations]
    T --> C[Recherche de candidats]
    C --> E[Règles et décision]
    E --> O[Résultats]
```

### Déroulement du premier modèle

1. Charger la version du modèle et vérifier qu'elle est utilisable.
2. Convertir les deux entrées en représentation commune et vérifier leurs champs et types.
3. Appliquer les transformations propres à chaque côté.
4. Constituer des couples candidats, puis appliquer les mappings, règles et politique de décision.
5. Retourner les décisions, leurs scores et les éléments explicatifs.

### Avantages et limites du premier modèle

- **Avantages** : conception simple, peu de composants, adaptée à l'expérimentation et aux petits volumes.
- **Limites** : la mémoire et la durée de requête bornent les volumes ; une interruption peut imposer de tout recommencer ; le suivi des traitements longs est limité.
- **Écart avec l'existant** : l'ingestion actuelle persiste les données. Un traitement réellement éphémère demanderait donc un parcours distinct ou une évolution explicite de cette ingestion.

Cette architecture convient à un premier prototype ou à des rapprochements courts et ponctuels.

## 2. Exécution par lots avec suivi des runs

Les deux jeux sont d'abord ingérés. L'utilisateur lance ensuite un **run** qui référence explicitement les deux entrées et une version du modèle. Un worker exécute le traitement et enregistre son état et ses résultats.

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
    L[Fichier gauche] --> I[API Input]
    R[Fichier droit] --> I
    I --> D[(Entrées)]
    U[Utilisateur] --> A[Création du run]
    M[(Versions des modèles)] --> A
    D --> A
    A --> Q[File ou registre des runs]
    Q --> W[Worker de rapprochement]
    W --> O[(Résultats et statut)]
    O --> X[API ou export]
```

### Déroulement du deuxième modèle

1. Ingérer les deux fichiers et récupérer leurs identifiants.
2. Créer un run avec l'identifiant et la version du modèle ainsi que les identifiants des entrées gauche et droite.
3. Vérifier la compatibilité des entrées et figer la définition utilisée pour le run.
4. Exécuter transformations, recherche de candidats, règles et décision.
5. Consulter le statut, puis récupérer les résultats et le bilan.

Le Core implémente ce parcours avec les statuts `pending`, `running`, `completed` et `failed`, décrits dans le contrat HTTP ci-dessus.

### Avantages et limites du deuxième modèle

- **Avantages** : suivi explicite, meilleure traçabilité, reprise envisageable, résultats consultables après traitement.
- **Limites** : davantage de composants ; gestion nécessaire des échecs, des relances, de la concurrence et de la durée de conservation.
- **Point important** : aujourd'hui, l'unicité des entrées repose sur le SHA-256 et une réingestion peut modifier leur côté dans le [dépôt des entrées](../src/core/repositories/input.py). Un run fiable devra associer `left` et `right` au run, sans dépendre d'un côté global mutable.

Cette architecture convient à un MVP orienté usage réel, lorsque le suivi et la reproductibilité comptent davantage que la simplicité maximale.

## 3. Traitement indexé en base, avec worker

Cette variante conserve la notion de run, mais prépare les données dans une structure interrogeable et indexée. Le moteur utilise la base pour réduire le nombre de couples à évaluer, puis applique la logique du modèle aux candidats retenus.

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
    L[Fichier gauche] --> I[Ingestion]
    R[Fichier droit] --> I
    I --> P[Préparation et transformations]
    M[Version du modèle] --> P
    P --> D[(Données préparées et indexées)]
    D --> C[Recherche de candidats]
    C --> E[Évaluation des règles]
    E --> O[(Résultats du run)]
```

### Déroulement

1. Créer un run et préparer les deux jeux selon la version du modèle.
2. Stocker temporairement ou durablement les champs utiles à la recherche.
3. Rechercher les candidats à l'aide d'index : par exemple, une plage de dates et une devise.
4. Appliquer les règles et la politique de décision aux couples retenus.
5. Enregistrer les résultats et les indicateurs du run.

La sélection de candidats doit être définie avec soin : un filtre trop strict peut exclure une correspondance valide avant même l'évaluation des règles. Les stratégies d'indexation et de recherche seraient donc à définir et à vérifier en fonction du modèle.

### Avantages et limites

- **Avantages** : mieux adaptée aux volumes importants ; évite potentiellement de comparer chaque ligne gauche à chaque ligne droite.
- **Limites** : complexité de stockage, d'indexation et de nettoyage ; dépendance accrue aux capacités du SGBD ; difficulté à préserver exactement la sémantique des règles.
- **Écart avec l'existant** : les entrées Bronze et Silver sont stockées sous forme de jeux de données JSONB, et non comme lignes métier indexées individuellement : [modèle Bronze](../src/core/models/database/bronze.py) et [modèle Silver](../src/core/models/database/silver.py).

Cette architecture convient à une évolution après mesure des volumes et des performances de l'architecture par lots.

## Comparaison

| Critère | 1. En mémoire | 2. Runs par lots | 3. Traitement indexé |
| --- | --- | --- | --- |
| Complexité initiale | Faible | Moyenne | Élevée |
| Suivi des exécutions | Minimal | Explicite | Explicite |
| Reprise après interruption | Traitement à relancer | Envisageable | Envisageable, mais plus complexe |
| Volumes ciblés | Petits | Petits à moyens, selon implémentation | Plus importants |
| Persistance des données | Facultative par conception | À définir | Temporaire ou durable |
| Évolution depuis l'existant | Parcours éphémère à créer | Réutilise l'idée des entrées persistées | Nécessite une nouvelle organisation des données |

## Recommandation et décisions à prendre

L'architecture 2 est implémentée pour le MVP, avec un moteur en mémoire dans le worker. Elle rend le run et sa traçabilité explicites sans infrastructure d'indexation. L'architecture 3 pourrait ensuite optimiser la recherche de candidats sans changer le principe général du run.

Dans tous les cas, plusieurs décisions métier restent à formaliser : correspondances **un-à-un ou multiples**, traitement des candidats concurrents, gestion des valeurs absentes, conservation des données et niveau de détail des explications.

Le [modèle d'exemple](../generated/model.yml) présente une politique illustrative en `DRAFT`. La commande `concordia model create generated/model.yml --validate` vérifie la structure, les références et les opérations déclarées sans créer de modèle, et affiche les erreurs détectées ensemble. Les vérifications nécessitant une section mal formée sont différées jusqu'à sa correction ; la validité des données réelles et l'exécution du rapprochement ne sont pas garanties par cette validation. Les règles personnalisées ne peuvent pas encore être vérifiées.
