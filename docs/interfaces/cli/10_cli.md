# Client Line Interface (CLI)

[Retour au README — Démarrage rapide](../../../README.md#demarrage-rapide)

L'interface CLI sera développée comme un composant à part. Cependant pour la structuration du projet, les contours seront écrits en amont de l'API. Cependant, la CLI ne sera qu'un client des API et interagira avec elles pour effectuer les différentes opérations prévues par le projet.

## Contours des fonctionnalités de la CLI

- nom: Concordia-CLI
- commande: `concordia`
- privilèges: utilisateur standard sauf configuration

## Arborescence des commandes

```tree
concordia [--help|--version/-v]
    │
    ├── health [ai|config|core|input|output]
    │
    ├── config (sudo)
    │    ├── cli
    │    │    ├── show [--json]
    │    │    ├── erase [--yes]
    │    │    ├── token
    │    │    │    ├── stdr
    │    │    │    └── cnfg
    │    │    │
    │    │    ├── address
    │    │    │    ├── --core <core_address>
    │    │    │    └── --cli <cli_address>
    │    │    │
    │    │    └── ports
    │    │         ├── --core <core_port>
    │    │         ├── --input <input_port>
    │    │         ├── --output <output_port>
    │    │         ├── --ia <ia_port>
    │    │         └── --config <config_port>
    │    │
    │    └── instance
    │         ├── template <output/path/> [--json|--yaml]
    │         ├── show [--json|--yaml]
    │         └── set <path/to/file.conf> [--dry-run]
    │
    ├── ports
    │    └── input
    │         ├── left <path/to/file.format> [--xlsx|--csv|--json]
    │         └── right <path/to/file.format> [--xlsx|--csv|--json]
    │
    ├── model
    │    ├── template <output/path/> [--json|--yaml]
    │    ├── ls [--json|--yaml]
    │    ├── get <model_id>
    │    ├── archive <model_id>
    │    ├── create <path/to/file.format> [--validate] [--dry-run]
    │    └── update <input/path/file.format> [--validate] [--dry-run]
    │
    └── run
         ├── start <model_id> <uuid_gauche,uuid_droit> [--model-version <version>] [--force]
         ├── status <run_uuid>
         ├── results <run_uuid> [--output <fichier.json>]
         └── export <run_uuid> (--csv|--json|--sql) --output <fichier> [--force]
```

La commande `concordia config cli erase` restaure les valeurs par défaut de la configuration et supprime les tokens du trousseau utilisateur. Elle demande une confirmation, sauf avec `--yes`. Les ports configurables doivent être compris entre 1 et 65535 ; seules les options fournies sont modifiées.

Sous Linux et macOS, les commandes de configuration automatiquement relancées avec élévation accèdent à la configuration de l'utilisateur à l'origine de la commande, comme les autres commandes CLI. Le répertoire `XDG_CONFIG_HOME` éventuel est conservé. Une ancienne configuration enregistrée dans le compte administrateur n'est pas importée automatiquement ; les paramètres souhaités doivent être saisis à nouveau.

Les résultats sont affichés sur la sortie standard et les erreurs sur la sortie d'erreur. Les sorties JSON restent exploitables par les scripts ; les identifiants et les chemins retournés seuls ne sont pas décorés.

### Lancer un rapprochement

```bash
LEFT=$(concordia ports input left invoices.xlsx --xlsx)
RIGHT=$(concordia ports input right payments.xlsx --xlsx)

RUN=$(concordia run start "$MODEL" "$LEFT,$RIGHT")
concordia run status "$RUN"

# Une fois le statut completed :
concordia run results "$RUN"
concordia run results "$RUN" --output ./result.json
```

`start` affiche l'UUID du run sans attendre sa fin. Le premier UUID Bronze désigne le côté gauche, le second le côté droit. Le Core fige par défaut la dernière version utilisable et non archivée du modèle ; `--model-version` permet d'en demander une autre, qui doit aussi être non archivée et ne pas être `DRAFT`. Les runs acceptés avant l'archivage conservent leur modèle figé. `status` affiche le JSON du Core, y compris le motif si le statut est `failed`. `results` affiche le JSON détaillé sur stdout ou le copie dans un nouveau fichier sans écrasement. Tant que le statut n'est pas `completed`, la commande signale l'erreur sur stderr et ne crée aucun fichier.

### Lister, auditer, annuler ou relancer des runs

```bash
concordia run ls
concordia run ls --status failed --limit 20 --offset 0
concordia run audit "$LEFT" --output ./audit.json
concordia run cancel "$RUN"
concordia run retry "$RUN"
```

`ls` affiche une page JSON contenant `items`, `total`, `limit` et `offset`. Le filtre `--status` accepte uniquement `pending`, `running`, `completed` ou `failed`.

Une relance est refusée si la version du modèle est archivée ; l'audit des résultats historiques reste disponible.

`audit` rejoue les transformations du modèle associé au jeu Bronze et les compare au jeu Silver enregistré. La trace contient chaque ligne source, les opérations avant/après, la sortie recalculée et l'indicateur `matches_silver`. Sans `--output`, le JSON est affiché sur stdout. Avec `--output`, il est écrit dans un nouveau fichier sans écrasement.

`cancel` annule uniquement un run `pending`. Un run `running`, `completed` ou déjà annulé est refusé avec le statut HTTP 409.

`retry` remet uniquement un run `failed` dans la file avec l'état `pending`. Les anciennes références Silver et les anciens résultats sont supprimés avant le nouvel essai. Un run qui n'est pas échoué est refusé avec le statut HTTP 409.

Par défaut, le Core limite chaque run à 10 000 candidats, paires et groupes compris. L'option `--force` supprime cette limite pour le run demandé, sans désactiver les autres validations. Elle peut entraîner une consommation importante de temps et de mémoire, notamment avec les groupements. Un run déjà en échec doit être relancé avec un nouvel appel à `start`.

Le rapprochement parcourt les lignes gauches dans leur ordre et recherche, pour chacune, le meilleur score parmi les lignes droites non réservées. Un match 1-à-1 confirmé réserve les deux lignes. En cas d'égalité, toutes les meilleures propositions sont ambiguës et ne réservent aucune ligne ; une proposition sous le seuil de match ne réserve pas non plus de ligne. Les groupes configurés sont ensuite évalués sur les lignes non confirmées, et les groupes confirmés concurrents restent ambigus. Le résultat dépend donc de l'ordre des lignes gauches.

Chaque décision contient les numéros de ligne, les opérations source, les seuils de décision, les règles évaluées, leurs valeurs comparées et paramètres, ainsi que les contributions au score. Les étapes non exécutées après un `stop` sont signalées sans être évaluées. La similarité mesurée et les écarts des règles de tolérance sont également conservés lorsqu'ils sont disponibles. `unmatched_left` et `unmatched_right` regroupent les opérations sans match confirmé, y compris celles faisant l'objet de propositions ambiguës. Les anciens résultats restent consultables ; les nouveaux détails y sont absents ou nuls.

Les propositions ambiguës peuvent être confirmées ou rejetées depuis l'interface ou via `POST /run/{id}/reviews` : fournir `candidate_index` (index de `decisions` à partir de zéro), `action` (`confirm` ou `reject`), `reason` facultatif et `expected_revision` égal à `review_revision` dans les résultats. Un conflit ou une révision obsolète renvoie HTTP 409. `reviews` conserve l'historique ; `review` sur chaque proposition indique sa dernière décision. Le `status` et les diagnostics restent ceux du moteur automatique, tandis que `matches`, `ambiguous` et les opérations non rapprochées reflètent les décisions humaines. `GET /run/{id}/model-snapshot` restitue le modèle figé au lancement pour interpréter ces décisions.

L'action `confirm_exclusive` confirme le candidat choisi et rejette dans la même transaction les autres candidats ambigus partageant au moins une ligne gauche ou droite avec lui, sauf ceux déjà rejetés. Les rapprochements déjà confirmés restent protégés par le contrôle de conflit. La réponse reste l'événement `confirm` du candidat choisi ; son `id` correspond à la nouvelle `review_revision`. Les rejets associés figurent aussi dans l'historique, avec une justification identifiant la proposition confirmée.

Pour chaque ligne gauche dont le meilleur candidat disponible reste sous le seuil d'ambiguïté, `below_threshold` contient ce candidat ou tous les meilleurs candidats ex æquo avec leurs diagnostics. Ces candidats ne réservent aucune ligne et ne sont pas comptés parmi les matchs ou les propositions ambiguës.

Pour une étape contenant une règle individuelle de similarité, le poids est attribué en entier si le seuil de la règle est atteint ; sinon, sa contribution vaut le poids multiplié par la similarité mesurée. Les étapes combinant plusieurs règles conservent leur logique booléenne et leur poids entier.

Le format d'un input doit être précisé avec exactement une option parmi `--xlsx`, `--csv` et `--json`; l'extension du fichier n'est pas utilisée. Un fichier peut donc être transmis sans extension. Les commandes `left` et `right` affichent uniquement l'identifiant de l'input en cas de succès.

### Exporter les opérations rapprochées

La CLI appelle directement le port Output pour télécharger les opérations d'un run terminé :

```bash
concordia run export "$RUN" --csv --output ./rapprochement.csv
concordia run export "$RUN" --json --output ./rapprochement.json
concordia run export "$RUN" --sql --output ./rapprochement.sql
```

Une seule option de format est autorisée. `--output` désigne un nouveau fichier ; son écrasement est refusé. Le run doit être `completed`. Les résultats historiques sans données source nécessaires sont refusés explicitement.

L'export est limité à 100 Mio. L'option `--force` autorise le dépassement. La réponse HTTP est écrite localement uniquement après réception complète.

Les trois formats contiennent les mêmes lignes et colonnes : `status`, `group_id`, `score`, `source_line_left`, `source_line_right`, puis les champs source préfixés par `left_` ou `right_`. Toutes les valeurs non nulles sont représentées sous forme de chaînes. Le CSV utilise UTF-8 et une virgule comme séparateur ; les valeurs nulles et les chaînes vides y sont toutes deux représentées par une cellule vide. Le JSON est un tableau d'objets et conserve les valeurs nulles. Le SQL est un script créant la table `reconciliation`, suivi d'un seul `INSERT` à plusieurs lignes lorsque des opérations sont présentes, sans connexion à une base.

Un match 1-à-1 occupe une ligne. Pour un groupe 1-N ou N-1, l'opération unique est répétée. Pour un groupe N-M, chaque opération occupe une ligne sur son seul côté ; `group_id` relie les lignes sans attribuer de correspondance individuelle. Le score est répété sur chaque ligne du groupe. Les opérations sans match confirmé, y compris les propositions ambiguës, apparaissent chacune sur leur propre ligne avec `unmatched_left` ou `unmatched_right`. Les critères détaillés restent consultables avec `run results`.

Les confirmations humaines apparaissent comme des matchs. Dès qu'une décision humaine existe, la colonne `review_history` contient, sur la première ligne exportée correspondant à la première opération gauche concernée, un tableau JSON retraçant les actions, justifications, dates UTC, lignes et décision automatique. Les rejets restent des opérations non rapprochées sauf si une autre proposition a été confirmée.

Le téléchargement suit le flux suivant :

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
    subgraph container[Conteneur Concordia]
        direction TB
        output[Output :39271]
    end
    subgraph cli[Machine CLI]
        direction TB
        reconciliation[`reconciliation.csv`]
    end
    cli -->|GET /output/{run}/export| output
    output -->|CSV, JSON ou SQL| cli
    cli --> reconciliation
```

Avec le développement des **Connecteurs**, il sera alors possible d'avoir ce type de flux :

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
    classDef invisible fill:none,stroke:none,color:transparent;
    subgraph core[Core Concordia]
        invis[" "]:::invisible
        run[Run :39000]
        ports(Ports :39271)
        invis --> run
        run --> ports
    end
    subgraph cli[Machine CLI]
        address(Adresse CLI :39271)
    end
    subgraph connectors[Connecteurs]
        connector([Connecteur :39271])
        sql[(SQL)]
        alchemy[(SQLAlchemy)]
        connector --> sql
        connector --> alchemy
    end
    db[(Base de donnees)]
    core --> cli
    cli --> connectors
    connectors --> db
```

## Gestion des modèles

La commande `concordia model template <répertoire>` crée un `model.yml` commenté par défaut. L'option `--yaml` sélectionne explicitement YAML ; `--json` crée un `model.json` standard. Dans les deux cas, un `README.md` accompagne le modèle et fournit des exemples dans les deux formats. Les ressources et leurs explications sont embarquées dans la CLI et ne nécessitent ni documentation externe ni connexion au Core. Si l'un des fichiers à créer existe déjà, la commande échoue sans l'écraser. Le template est un point de départ à compléter avant validation.

`concordia model create <fichier>` accepte les fichiers `.yaml`, `.yml` et `.json`. L'identifiant fourni est conservé ; s'il est absent ou nul, un UUID est généré. La création est refusée si cet identifiant existe déjà, quelle que soit la version : une modification relève de `model update`. En cas de succès, la commande affiche l'identifiant du modèle.

`concordia model ls` affiche sous forme de tableau l'identifiant, le nom, la version, le statut et l'état d'archivage des modèles enregistrés. Avec `--json` ou `--yaml`, la sortie standard contient uniquement la liste dans le format choisi, éventuellement vide, et peut être redirigée vers un fichier. Ces options sont exclusives.

`concordia model get <identifiant>` affiche le document complet avec Rich. Avec `--json` ou `--yaml`, la sortie standard contient uniquement le document dans le format choisi et peut être redirigée vers un fichier. Ces options sont exclusives. En présence de plusieurs versions, un choix est proposé sur la sortie d'erreur lorsque l'entrée est interactive ; sinon, la version sémantique la plus récente est utilisée. L'option `--version <version>` sélectionne directement une version.

### Mise à jour

`concordia model update <fichier>` accepte un document YAML ou JSON complet dont `model.id` désigne un modèle existant. L'API correspondante est `PUT /model`. La commande affiche l'identifiant du modèle. La dernière version est déterminée par l'ordre numérique des trois composantes.

Pour créer une successeure en vérifiant que la version de départ n'a pas changé, l'API accepte le paramètre facultatif `base_version` sur `PUT /model`. La requête échoue avec un conflit si cette version n'est plus la dernière ou si le document ne demande pas une nouvelle version. Cette vérification s'applique aussi avec `dry_run=true`.

- `model_id` identifie le modèle logique ;
- `version` identifie une révision de ce modèle ;
- Le fichier devient la description déclarative de l'état/version souhaité.
- Une version non archivée qui n'est pas `AUTONOMOUS` peut être modifiée sur place, avec un statut inchangé ou progressant dans l'ordre `DRAFT`, `TEST`, `SURVEY`, `AUTONOMOUS`. Le contenu peut être modifié lors du passage à `AUTONOMOUS`.
- Une version `AUTONOMOUS` est immuable : seule une requête identique ou son archivage sans autre modification est accepté.
- Une version archivée ne peut pas être modifiée sur place, mais peut être suivie d'une nouvelle version non archivée. Une requête identique sur une version `AUTONOMOUS` archivée reste acceptée. La version précédente est archivée automatiquement lors de la création d'une nouvelle version.
- Depuis `1.0.1`, seules les nouvelles versions `1.0.2` (MINEURE), `1.1.0` (MAJEURE) et `2.0.0` (VERSION) sont autorisées : un seul numéro augmente de 1 et les suivants sont remis à zéro.
- Une version MINEURE conserve ou fait progresser le statut ; une version MAJEURE le conserve ou le fait régresser ; une nouvelle VERSION commence en `DRAFT`. Les transitions peuvent sauter des statuts.
- Une version antérieure, un saut de numéro ou la création d'une version archivée sont refusés.

## Validation des modèles avec `create` et `update`

Deux options avec des responsabilités différentes sont disponibles pour la validation des modèles :

- `--validate` pour la validation structurelle
- `--dry-run` pour la validation métier sans persistance

Pour faciliter la génération du fichier de modèles conformes, un template est fourni via la commande `concordia model template` ([documentation](../../03_Models.md)).

### Option `--validate`

Validation structurelle du document, sans création ni exécution métier :

- format YAML/JSON
- structure attendue
- champs obligatoires
- types
- valeurs syntaxiquement recevables
- références structurelles

La validation actuelle ne vérifie pas encore la disponibilité des opérations ni la validité de leurs paramètres.

### Option `--dry-run`

Validation métier de l'opération sans persistance de ses effets :

- possibilité d'effectuer l'opération demandée
- cohérence avec l'état courant du modèle
- contraintes de version
- contraintes liées au statut
- autres invariants métier

Pour `create`, la simulation vérifie actuellement l'unicité de l'identifiant et les contraintes de stockage ; les autres règles de versionnement et de statut restent à définir.

Lorsque les deux options sont présentes, la simulation inclut la validation structurelle.
