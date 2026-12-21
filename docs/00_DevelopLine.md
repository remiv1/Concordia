# Ligne de développement

[Retour au README — Documentation](../README.md#documentation)

Aujourd'hui, j'envisage le développement avec la ligne suivante :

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
  persist[Persistance]
  abs([Abstractions])
  models(Modèles de données)
  sgdb[(SGDB)]
  subgraph Définitions
    direction TB
    abs
    persist
    models
    sgdb
  end
  subgraph MVP
    direction LR
    tests([Tests])
    mecanism([Mécanismes])
    alg([Algorithmes])
    ui([Interfaces utilisateur])
    tests --> ui
    alg --> mecanism
    mecanism --> ui
  end
  subgraph V1
    direction LR
    features([Fonctionnalités])
    test([Tests])
    features <--> test
  end
  subgraph SaaS
    direction LR
    saas_features([Fonctionnalités SaaS])
    saas_persistance([Persistance])
    saas_tests([Tests SaaS])
    saas_features <--> saas_tests
    saas_persistance <--> saas_features
  end

  Définitions --> MVP
  MVP --> V1
  V1 --> SaaS
```

## Définitions

- **Persistance** : Gestion du stockage des données.
- **Abstractions** : mécanismes permettant au cœur de Concordia d'utiliser des capacités externes indépendamment de leur implémentation concrète.
- **Modèles de données** : Structures représentant les entités et leurs relations.
- **SGDB** : Systèmes de gestion des bases de données.

## MVP

- **Tests** : Vérification du bon fonctionnement des fonctionnalités du MVP.
- **Mécanismes** : Composants assurant la logique et le comportement de l'application.
- **Algorithmes** : Suites d'instructions pour résoudre des problèmes spécifiques.
- **Interfaces utilisateur** : Éléments permettant l'interaction avec l'utilisateur.

## V1

- **Fonctionnalités** : Capacités offertes par la version 1 de l'application.
- **Tests** : Vérification du bon fonctionnement des fonctionnalités de la version 1.

## SaaS

- **Fonctionnalités SaaS** : Capacités spécifiques aux services SaaS.
- **Persistance** : Gestion du stockage des données pour les services SaaS.
- **Tests SaaS** : Vérification du bon fonctionnement des fonctionnalités SaaS.
