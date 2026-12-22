# Concordia CLI

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![Typer](https://img.shields.io/badge/CLI-Typer-009688)](https://typer.tiangolo.com)

`Concordia CLI` est l'interface en ligne de commande pour le projet Concordia qui permet la réconciliation de données sur un mode déterministe tout en utilisant l'IA pour la définition des modèles de correspondance mais aussi pour proposer des réconciliations dont la validation déterministe, le fuzzi rapprochement ou l'apprentissage automatique n'ont pas pu déterminer le résultat.

Le détail de la CLI est visible dans la [documentation du projet](../../docs//interfaces/cli/10_cli.md).

La CLI est toujours en cours de développement et peut évoluer rapidement. L'état actuel est repris dans le tableau ci-dessous.

Le paquet distribué s'appelle `concordia-recon`. Après installation, la commande et le module Python restent accessibles sous le nom `concordia`.

| Groupe | Commandes principales | État |
| --- | --- | --- |
| `health` | Vérification des services | Implémenté |
| `config.cli` | `show`, `token`, `erase`, `address`, `ports` | Implémenté |
| `config.instance` | Template, affichage et modification | Prévu |
| `ports input` | Import `left` et `right` en CSV, XLSX ou JSON | Implémenté |
| `model` | `template`, `ls`, `get`, `create`, `update` | Implémenté |
| `run` | `start`, `status`, `results`, `export` | Implémenté |
