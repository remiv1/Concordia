# Client Line Interface (CLI)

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
    │    ├── input
    │    │    ├── left <path/to/file.format> [--xlsx|--csv|--json]
    │    │    └── right <path/to/file.format> [--xlsx|--csv|--json]
    │    │
    │    └── output <path/to/file.format> --timeout <seconds> [--port <listening_port>]
    │
    ├── model
    │    ├── template <output/path/> [--json|--yaml]
    │    ├── ls
    │    ├── get <model_id>
    │    ├── archive <model_id>
    │    ├── create <path/to/file.format> [--validate] [--dry-run]
    │    └── update <input/path/file.format> [--validate] [--dry-run]
    │
    └── run <model_id> <data> --output [file|database|stdout] [--json|--csv] [--port <listening_port>]
```

La commande `concordia config cli erase` restaure les valeurs par défaut de la configuration et supprime les tokens du trousseau utilisateur. Elle demande une confirmation, sauf avec `--yes`. Les ports configurables doivent être compris entre 1 et 65535 ; seules les options fournies sont modifiées.

Les résultats sont affichés sur la sortie standard et les erreurs sur la sortie d'erreur. Les sorties JSON restent exploitables par les scripts ; les identifiants et les chemins retournés seuls ne sont pas décorés.

> _**Lors du run, `<data>` peut être soit `<input_uuid>,<input_uuid>` ou `<contractual_json>`.

Cela pourrait ressembler à :

```bash
concordia run my_model_id "input_uuid1,input_uuid2" --output file --json
concordia run my_model_id '{"source": {"left": [...], "right": [...]}}' --output database
```

Ainsi un pipeline complet pourrait ressembler à :

```bash
LEFT=$(concordia ports input left invoices.xlsx --xlsx)
RIGHT=$(concordia ports input right payments.xlsx --xlsx)

concordia ports output ./result.csv --timeout 30
concordia run "$MODEL" "$LEFT,$RIGHT" --output file --csv
```

Le format d'un input doit être précisé avec exactement une option parmi `--xlsx`, `--csv` et `--json`; l'extension du fichier n'est pas utilisée. Un fichier peut donc être transmis sans extension. Les commandes `left` et `right` affichent uniquement l'identifiant de l'input en cas de succès.

Conceptuellement, nous aurons le flux suivant :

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
        host[Hôte :49271]
        output -.-> |mapping| host
    end
    subgraph cli[Machine CLI]
        direction TB
        address[Adresse CLI :49271]
        reconciliation[`reconciliation.csv`]
        address -.-> |écoute locale| reconciliation
    end
    container --> cli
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
        address(Adresse CLI :49271)
    end
    subgraph connectors[Connecteurs]
        connector([Connecteur :49271])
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

`concordia model ls` affiche sous forme de tableau l'identifiant, le nom, la version, le statut et l'état d'archivage des modèles enregistrés.

`concordia model get <identifiant>` affiche le document complet avec Rich. Avec `--json` ou `--yaml`, la sortie standard contient uniquement le document dans le format choisi et peut être redirigée vers un fichier. Ces options sont exclusives. En présence de plusieurs versions, un choix est proposé sur la sortie d'erreur lorsque l'entrée est interactive ; sinon, la version sémantique la plus récente est utilisée. L'option `--version <version>` sélectionne directement une version.

### Mise à jour

model update applique le fichier fourni à la version explicitement désignée dans ce fichier. Si cette version existe et reste modifiable, elle est mise à jour. Si le numéro de version désigne une nouvelle version, Concordia crée cette version selon les règles de versionnement.

- `model_id` identifie le modèle logique ;
- `version` identifie une révision de ce modèle ;
- Le fichier devient la description déclarative de l'état/version souhaité.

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
