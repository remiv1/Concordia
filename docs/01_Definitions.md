# Définitions

[Retour au README — Documentation](../README.md#documentation)

## Persistance

La persistance de données doit se faire par étape. Le MVP doit être fonctionnel sans sur-ingénierie. Je définie donc trois niveaux de persistance correspondant aux différentes phases de développement : MVP, V1 et SaaS.

| Domaine | Persistance | Priorité |
| --- | --- | --- |
| Modèles de concordance | Oui | MVP |
| Version des modèles | Oui | MVP |
| Configuration des projets | Oui | MVP |
| Utilisateurs / Rôles | Oui | V1 |
| Configuration IA | Oui | V1 |
| Secrets/Credentials | Oui | V1 |
| Historique des exécutions | Oui | MVP - V1 |
| Données sources importées | Facultatif | SaaS |
| Données réconciliées | Facultatif, Configurable | SaaS |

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
  concordia[Concordia]
  projet[Projet + Modèles]
  postgre[PostgreSQL]
  sqlserver[SQL Server]
  fichiers[Fichiers - API]
  recon[Réconciliations]
  dest{Destination}
  client[(DB Client)]
  concor[(DB Concordia)]

  subgraph Réconciliations
    direction LR
    concordia -.-> projet 
    projet -.-> postgre
    projet -.-> sqlserver
    projet -.-> fichiers
    postgre --> recon
    sqlserver --> recon
    fichiers --> recon
  end
  subgraph Persistance
    direction LR
    dest --> client
    dest --> concor
  end
  Réconciliations ==> Persistance
```

Cependant, la persistance de données peut aboutir à un certain nombre de difficultés :

- SGDB différents et donc connecteurs ou abstraction de code exponentiels
- Gestion des versions et migrations de schéma complexe
- Performance et optimisation des requêtes sur différents SGDB
- Cohérence des données entre les différentes sources et destinations

J'envisage donc des ports de délivrance de données pour y centraliser la persistance et simplifier l'accès aux différentes sources de données.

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
flowchart RL
  dep[Départ]:::departure
  p(Ports):::port
  classDef departure fill:#00b4c6,stroke:#00b4c6,stroke-width:2px;
  classDef port fill:#dcdcdc,stroke:#00b4c6,stroke-width:5px;
  subgraph Environnement utilisateur
    files[Fichiers XLSX-CSV-JSON]:::departure
    SGDBtarget[SGDB cible]
    iam[Modèle IA]
  end
  subgraph Concordia
    subgraph Ports
      conf_port(Configuration):::port
      sources_port(Sources):::port
      results_port(Résultats):::port
      ial_port(Liaisons IA):::port
    end
    subgraph Core
      sqlite[(SQLite)]
      models[Modèles]
      result[Résultat]
      configuration[Configuration]
      ia([IA])
      ia -.-> models
    end
  end
  sources_port ==> Core
  models <--> result
  models -.- sqlite
  models -.- configuration
  files ==> sources_port
  result ==> results_port ==>|Conneteur| SGDBtarget
  ia --> ial_port --> iam
  configuration --> conf_port
  conf_port -.-> files
  conf_port -.->|Conneteur| SGDBtarget
```

Ainsi la persistance des données serait limitée aux modèles juqsqu'au MVP. Les fichiers seront déposés par les ports Sources et les résultats seront récupérés via les ports Résultats.

Ensuite des connecteurs seront développés entre le MVP et la V1 pour permettre une intégration plus large des sources et destinations de données.

En V1, on pourrait avoir conceptuellement :

| Stratégie | Principe |
| --- | --- |
| NONE | Aucune donnée d'exécution conservée par Concordia (par exemple provenance d'une base de données externe) |
| SELECTIVE | Uniquement certaines données utiles |
| FULL | Toutes les données d'exécution sont conservées par Concordia |
| BINARY | Les fichiers binaires d'entrée sont conservés par Concordia |

## Abstractions

Concordia doit pouvoir fonctionner indépendamment du format concret de ses entrées, de la destination de ses sorties et de l'implémentation des services externes dont il dépend.

Les abstractions ont pour objectif d'isoler le Core de ces implémentations.

Les premières familles identifiées concernent :

- **Entrées** : pouvant provenir d'un fichier ou d'une API. Les fichiers pris en charge initialement pourront notamment être XLSX, CSV et JSON ;
- **Sorties** : pouvant être émises sous forme de fichier ou exposées par API. Les formats de fichiers envisagés sont notamment CSV et JSON ;
- **Liaisons IA** : dont les besoins d'abstraction devront être déterminés expérimentalement à partir d'implémentations locales et cloud.

Les ports désignent les moyens de communication permettant à ces données d'entrer dans Concordia ou d'en sortir. Ils ne constituent pas eux-mêmes les abstractions.

Les systèmes nécessitant une adaptation particulière, notamment les SGDB, peuvent être pris en charge par des connecteurs chargés de transformer les données échangées vers le mécanisme cible.

Les configurations ne constituent pas nécessairement une abstraction. Elles peuvent être définies comme des contrats de données décrivant le comportement attendu de Concordia et les implémentations à utiliser.

Conceptuellement, nous aurions les abstractions suivantes :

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
  ia([IA])
  common_repr[Représentation commune]
  subgraph Input
    input[Sources]
    file_in[Fichiers CSV/XLSX/JSON]
    API_in[API Entrante]
  end
  subgraph Output
    output[Résultats]
    file_out[Fichiers CSV/JSON]
    API_out[API Sortante]
  end
  subgraph IA
    ia([IA])
    Local
    Cloud
  end
  subgraph OUTPUT
    connecteurs[Connecteurs]
    SQL
    ORM
  end
  common_repr[Représentation commune]
  input --> file_in
  input --> API_in
  output --> API_out
  API_in --> common_repr
  API_out --> common_repr
  file_in --> common_repr
  file_out --> common_repr
  output --> file_out
  ia --> Local
  ia --> Cloud
  IA --> common_repr
  common_repr --> OUTPUT
  connecteurs --> SQL
  connecteurs --> ORM
```
