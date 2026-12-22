# Concordia

![Logo Concordia](docs/logo.svg)

[![CI](https://img.shields.io/github/actions/workflow/status/remiv1/Concordia/ci.yml?branch=main&label=CI&logo=github)](https://github.com/remiv1/Concordia/actions/workflows/ci.yml)
[![Licence AGPL v3](https://img.shields.io/badge/Licence-AGPLv3-blue.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Concordia CLI v0.1.0](https://img.shields.io/badge/CLI-v0.1.0-009688?logo=typer&logoColor=white)](https://pypi.org/project/concordia-recon/)

Concordia est une plateforme expérimentale de rapprochement de données. Elle vise à combiner des modèles déclaratifs, des règles déterministes, des tests métier et une assistance IA afin de rendre les décisions explicables, reproductibles et progressivement autonomes.

Le projet est au stade Alpha. Les composants implémentés permettent déjà d'importer des fichiers, de gérer des modèles, d'exécuter des rapprochements et d'exporter les résultats.

## Sommaire

- [Concordia](#concordia)
  - [Sommaire](#sommaire)
  - [État actuel](#état-actuel)
  - [Fonctionnalités disponibles](#fonctionnalités-disponibles)
    - [CLI](#cli)
    - [Core](#core)
    - [Ports de données](#ports-de-données)
  - [Démarrage rapide](#démarrage-rapide)
    - [Prérequis](#prérequis)
    - [Installer la CLI](#installer-la-cli)
    - [Lancer les tests](#lancer-les-tests)
  - [Documentation](#documentation)
  - [Développement](#développement)

## État actuel

| Domaine | État |
| --- | --- |
| Import CSV, XLSX et JSON | Implémenté |
| Modèles YAML/JSON | Création, mise à jour, liste, lecture et templates implémentés |
| Rapprochement déterministe | Implémenté, avec scores, règles, diagnostics et résolution humaine traçable des ambiguïtés |
| Exécution asynchrone | Implémentée |
| Export CSV, JSON et SQL | Implémenté |
| CLI Typer | Implémentée pour les modèles, ports, exécutions et configuration |
| API Core, Input, Output et Configuration | Implémentées |
| Interface graphique | Atelier Flask/HTMX : modèles, imports, exécutions, audit et exports |
| Assistance IA | Structure prévue, sans intégration complète |
| Persistance SaaS et utilisateurs | Hors périmètre du MVP |

La plateforme reste en cours de stabilisation : les contrats, formats de modèles et comportements seront complétés à mesure que les scénarios métier sont validés.

[Retour au sommaire](#sommaire)

## Fonctionnalités disponibles

### CLI

La CLI `concordia` utilise les APIs locales pour :

- vérifier la santé des services ;
- configurer les adresses, ports et jetons ;
- importer des fichiers à gauche et à droite ;
- créer, consulter, lister, archiver et mettre à jour des modèles ;
- lancer une exécution, consulter son statut et récupérer ses résultats ;
- lister, auditer, annuler ou relancer des exécutions ;
- télécharger un export CSV, JSON ou SQL depuis le service Output.

Les options, exemples et règles détaillées sont décrits dans la [documentation de la CLI](docs/interfaces/cli/10_cli.md).

### Core

Le Core expose les opérations de gestion des modèles, d'exécution et de rapprochement. Le moteur prend en charge les transformations, règles, tolérances, similarités, groupes et décisions explicables.

Le format déclaratif des modèles est documenté dans [Modèles Concordia](docs/03_Models.md).

### Ports de données

| Port | Composant | Fonction |
| --- | --- | --- |
| 39000 | API Core | Contrats, modèles et exécutions |
| 39100 | API UI | Interface utilisateur prévue |
| 39270 | API Input | Réception des fichiers |
| 39271 | API Output | Réception des exports |
| 39272 | API IA | Intégration IA prévue |
| 39273 | API Configuration | Configuration protégée |

Les flux réseau et les composants sont détaillés dans [Architecture](docs/02_Architecture.md).

[Retour au sommaire](#sommaire)

## Démarrage rapide

### Prérequis

- Python 3.14 ;
- Docker ou Podman pour exécuter le Core ;
- les dépendances Python listées dans `requirements.txt` et `requirements.test.txt`.

### Installer la CLI

La distribution s'appelle `concordia-recon` ; la commande et le module Python
restent `concordia`. Installation depuis le dépôt :

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ./src/cli
concordia --help
```

### Lancer les tests

```bash
python -m pip install -r requirements.test.txt
python -m pytest -v -m 'not integration' tests/core
python -m pytest -v -m 'not integration' tests/cli
```

Pour les tests d'intégration CLI avec conteneur, utiliser le script adapté à l'environnement :

```bash
bash tests/cli/run_instance_tests.sh
```

Le détail des commandes disponibles se trouve dans la [documentation de la CLI](docs/interfaces/cli/10_cli.md).

[Retour au sommaire](#sommaire)

## Documentation

- [Ligne de développement](docs/00_DevelopLine.md) — jalons MVP, V1 et SaaS.
- [Définitions](docs/01_Definitions.md) — persistance, abstractions et connecteurs.
- [Architecture](docs/02_Architecture.md) — APIs, ports et flux.
- [Modèles Concordia](docs/03_Models.md) — transformations, règles, décisions et rapports.
- [Interface CLI](docs/interfaces/cli/10_cli.md) — commandes, options et exemples.
- [Interface GUI](docs/interfaces/gui/20_gui.md) — démarrage, éditeur visuel et fonctions personnalisées.

## Développement

La CI exécute les tests unitaires Core et CLI, construit le paquet CLI et construit puis teste l'image Core.

- Les tests Core couvrent la configuration, les modèles, les exécutions, les exports, les règles et les transformations.
- Les tests CLI couvrent la configuration, les commandes, les ports, les modèles et les rapprochements.
- La validation Python utilise la configuration [`pyrightconfig.json`](pyrightconfig.json).

La licence du dépôt est [GNU AGPL v3](LICENSE).

[Retour au sommaire](#sommaire)
