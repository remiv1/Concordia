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

## Gestion des modèles `concordia models update`

model update applique le fichier fourni à la version explicitement désignée dans ce fichier. Si cette version existe et reste modifiable, elle est mise à jour. Si le numéro de version désigne une nouvelle version, Concordia crée cette version selon les règles de versionnement.

- `model_id` identifie le modèle logique ;
- `version` identifie une révision de ce modèle ;
- Le fichier devient la description déclarative de l'état/version souhaité.

## Validation des modèles avec `create` et `update`

Deux options avec des responsabilités différentes sont disponibles pour la validation des modèles :

- `--validate` pour la validation structurelle
- `--dry-run` pour la validation métier sans persistance

Pour faciliter la génération du fichier de modèles conformes, un template sera fourni à l'utilisateur via la commande `concordia models template` ([documentation](../../03_Models.md))

### Option `--validate`

Validation structurelle du document, sans exécution métier :

- format YAML/JSON
- structure attendue
- champs obligatoires
- types
- valeurs syntaxiquement recevables
- références structurelles

### Option `--dry-run`

Validation métier de l'opération sans persistance de ses effets :

- possibilité d'effectuer l'opération demandée
- cohérence avec l'état courant du modèle
- contraintes de version
- contraintes liées au statut
- autres invariants métier
