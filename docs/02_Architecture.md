# Architecture

[Retour au README — Fonctionnalités disponibles](../README.md#fonctionnalites-disponibles)

## Réseau et APIs

La notion de ports n'est pas abstraite, mais représente des ports de communication réseau permettant aux différents composants de Concordia d'échanger des données via leurs API respectives.

Je le formaliserais ainsi :

| Port (exemple) | Rôle | Sens Principal |
| --- | --- | --- |
| 39000 | API Core contratuelle | ↔ |
| 39270 | API Input | fichiers → Pipeline → API |
| 39271 | API Output | API → Pipeline → fichiers |
| 39272 | API IA | API ↔ IA |
| 39273 | API Configuration protégée | Administration/configuration |

### :39000 API Core contractuelle

Tout ce qui rentre ou sort via le contrat de l'API passe par ce port. Donc si les données sont passées parfaitement conformes à Concordia, elles ne passeront pas par le worker de prétraitement mais directement par l'API.

### :39100 API UI

Ce port sert l'[atelier Flask/HTMX](interfaces/gui/20_gui.md), déployé
séparément. Il dialogue côté serveur avec les APIs Core, Input et Output ;
le navigateur ne reçoit pas leur jeton d'accès.

### :39270 API Input

Ce port est un véritable adaptateur pour les sources de données. Il pourra recevoir aussi bien des fichiers JSON, CSV ou XLSX dans un premier temps, avant d'éventuellement prendre en charge d'autres formats ou sources de données. Ces données seront alors transformées sans normalisation préalable et transmises à l'API dans le format contractuel attendu.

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
    XLSX
    CSV
    JSON
    API[API Core:39000]
    work[API Input:39270]
    XLSX --> work
    CSV --> work
    JSON --> work
    work -->|Conversion/Validation| API
```

### :39271 API Output

Ce port fournit les résultats finalisés sous forme de fichiers CSV, JSON ou SQL. La CLI récupère directement le contenu auprès de l'API, sans serveur temporaire sur la machine cliente.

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
    API[API Core:39000]
    output{Type de sortie}
    subgraph Sortie Fichiers
        work[API Output:39271]
        CSV
        JSON
    end
    subgraph bdd[Sortie Base de Données]
        conn([Connecteurs])
        sqlite[SQLite]
    end
    API -->|Résultats| output
    output -->|Fichiers| work
    output -->|Base de Données| bdd
    output -->|Contractuel| API
    work --> CSV
    work --> JSON
```

### :39272 API IA

Ce port permet à Concordia de communiquer avec des services d'intelligence artificielle. Il peut recevoir des requêtes de l'API et transmettre les résultats de l'IA vers l'API.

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
    API[API Core:39000]
    IA[API IA:39272]
    API -->|Requêtes IA| IA
    IA -->|Résultats IA| API
```

### :39273 API Configuration protégée

Les YAML initiaux permettent le bootstrap, mais pas les modifications dynamiques de Concordia. Si on veut modifier la configuration en cours d'exécution, il faudra passer par ce port pour transmettre les nouvelles configurations à Concordia.

## Superviseur supervisord

Pour lancer toutes les composantes de Concordia, on utiliserait `supervisord` avec un fichier de configuration approprié.
