# Concordia

![Logo Concordia](docs/logo.svg)

[![CI](https://img.shields.io/github/actions/workflow/status/remiv1/Concordia/ci.yml?branch=main&label=CI&logo=github)](https://github.com/remiv1/Concordia/actions/workflows/ci.yml)
[![Licence AGPL v3](https://img.shields.io/badge/Licence-AGPLv3-blue.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Concordia CLI v0.1.0](https://img.shields.io/badge/CLI-v0.1.0-009688?logo=typer&logoColor=white)](https://pypi.org/project/concordia-recon/)

Concordia est une plateforme expérimentale de rapprochement de données. Elle vise à combiner des modèles déclaratifs, des règles déterministes, des tests métier et une assistance IA afin de rendre les décisions explicables, reproductibles et progressivement autonomes.

Le projet est au stade Alpha. Les composants implémentés permettent déjà d'importer des fichiers, de gérer des modèles, d'exécuter des rapprochements et d'exporter les résultats.

**L'IA s'intègre à deux moments du workflow** : proposer un premier modèle à partir des fichiers, puis proposer son évolution à partir des ambiguïtés résolues par un humain. Le moteur de rapprochement reste déterministe ; les propositions de modèles sont toujours revues et validées séparément. [Activer l'assistance IA](#activer-lassistance-ia).

## Sommaire

- [Concordia](#concordia)
  - [Sommaire](#sommaire)
  - [État actuel](#état-actuel)
  - [Fonctionnalités disponibles](#fonctionnalités-disponibles)
    - [CLI](#cli)
    - [Core](#core)
    - [Workflows IA](#workflows-ia)
    - [Ports de données](#ports-de-données)
  - [Démarrage rapide](#démarrage-rapide)
    - [Prérequis](#prérequis)
    - [Installer la CLI](#installer-la-cli)
    - [Activer l'assistance IA](#activer-lassistance-ia)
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
| API Core, Input, Output, IA et Configuration | Implémentées |
| Interface graphique | Atelier Flask/HTMX : modèles, imports, exécutions, audit et exports |
| Assistance IA | Création assistée et propositions d'évolution soumises à validation humaine |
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

### Workflows IA

| Étape | Assistance proposée | Validation humaine |
| --- | --- | --- |
| Création du modèle | Analyse d'un échantillon des deux fichiers CSV ou JSON et proposition d'un modèle complet | Revue du brouillon dans l'éditeur, puis enregistrement explicite |
| Amélioration du modèle | Analyse des dernières décisions humaines et de leurs justifications dans les runs de la version courante | Revue d'une proposition persistée, puis création d'une nouvelle version |

La validation d'un rapprochement ambigu **ne modifie jamais le modèle**. La personne qui arbitre les opérations et celle qui valide l'évolution du modèle peuvent être différentes ; l'atelier ne gère toutefois pas les comptes ni les droits individuels.

- Fournisseur, modèle, URL, délai et budget de sortie sont configurables.
- Connecteurs disponibles : API compatible OpenAI et Anthropic natif.
- Les deux workflows utilisent un **schéma JSON strict avec Structured Outputs** sur le connecteur compatible OpenAI, puis les validations métier Concordia. Un fournisseur incompatible provoque une erreur explicite.
- Les appels sont déclenchés à la demande ; l'IA est désactivée par défaut et n'est pas nécessaire pour exécuter les rapprochements.

Les échantillons, les valeurs des opérations et les justifications sont transmis au fournisseur sélectionné : vérifier leur sensibilité et les conditions de traitement avant toute activation. Les champs auteur et responsable sont retirés des modèles transmis, mais cela n'anonymise pas les données métier.

Voir [Architecture — API IA](docs/02_Architecture.md#39272-api-ia) et [Interface GUI](docs/interfaces/gui/20_gui.md).

### Ports de données

| Port | Composant | Fonction |
| --- | --- | --- |
| 39000 | API Core | Contrats, modèles et exécutions |
| 39100 | API UI | Atelier de modèles, exécutions et revue humaine |
| 39270 | API Input | Réception des fichiers |
| 39271 | API Output | Réception des exports |
| 39272 | API IA | Création assistée et propositions d'évolution de modèles |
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

### Activer l'assistance IA

Le connecteur est inclus dans l'image Core : aucun service OpenAI supplémentaire n'est à installer dans Concordia. Il faut un accès au fournisseur, un modèle compatible et, pour OpenAI, une clé API avec facturation et droits adaptés.

**1. Configurer le fournisseur.** Créer `config-perso.yml` à la racine du dépôt, ou adapter sa section `ai` si le fichier existe déjà :

```yaml
ai:
  enabled: true
  provider: openai_compatible
  base_url: https://api.openai.com/v1/
  model: gpt-6-luna
  timeout_seconds: 120
  max_output_tokens: 16384
  secret:
    file: /etc/concordia/openai-secret
```

Le délai et le plafond de tokens sont des paramètres de départ à ajuster au modèle et aux données. La configuration est lue par le service IA depuis `/etc/concordia/config.yml`, **pas directement depuis le fichier du dépôt**.

**2. Fournir le secret séparément.** Créer un fichier local `openai-secret` contenant uniquement la clé API, sans l'inscrire dans le YAML, l'image ou Git. Un saut de ligne final est accepté. Le fichier doit être lisible par l'utilisateur du service Core (UID `1000`) ; avec des droits `0400`, son propriétaire doit correspondre à cet utilisateur.

Pour **Podman rootless**, préparer le fichier existant depuis la racine du dépôt :

```bash
chmod 0400 openai-secret
podman unshare chown 1000 openai-secret
```

Cette dernière commande attribue le fichier à l'UID du service dans l'espace de noms Podman. Pour Docker ou un autre déploiement, adapter le propriétaire à la correspondance des UID. Les fichiers `*-perso*` et `*-secret*` sont exclus par le `.gitignore` du dépôt.

On peut remplacer `secret.file` par `secret.environment: CONCORDIA_AI_API_KEY`, à condition de transmettre cette variable **au service IA dans le conteneur**. Une seule source de secret est autorisée.

**3. Construire et lancer le Core avec les montages.** Préparer un fichier `.env` non versionné contenant notamment `CONCORDIA_BEARER_TOKEN` et `CONCORDIA_CONF_BEARER_TOKEN`, avec des valeurs propres à l'instance :

```bash
podman build -f src/core/containerfile.core \
  -t ghcr.io/remiv1/concordia:pre src/core/

podman run --rm -d --name Concordia \
  -p 127.0.0.1:39000:39000 \
  -p 127.0.0.1:39270-39273:39270-39273 \
  --env-file .env \
  -v concordia-data:/data \
  -v "$(pwd)/config-perso.yml:/etc/concordia/config.yml:ro,Z" \
  -v "$(pwd)/openai-secret:/etc/concordia/openai-secret:ro,Z" \
  ghcr.io/remiv1/concordia:pre
```

Les deux fichiers sont montés en lecture seule ; `Z` adapte leur contexte SELinux au conteneur. Ne pas désactiver SELinux pour contourner une erreur de lecture. Si un conteneur `Concordia` existe déjà, l'arrêter avant de le recréer avec ces montages.

**4. Utiliser l'IA dans l'atelier.** Démarrer l'interface selon le [guide GUI](docs/interfaces/gui/20_gui.md#démarrer-latelier), avec le même jeton API et une clé de session UI propre à l'instance :

- **Créer un modèle → Fichiers** : sélectionner les deux fichiers, puis **Proposer un modèle avec l'IA**. L'échantillon comprend 10 % des lignes, arrondis au supérieur, avec un minimum de 15 lignes ou la totalité d'un fichier plus petit. Revoir et enregistrer le brouillon.
- **Exécutions** : arbitrer les rapprochements ambigus et, si nécessaire, renseigner une justification. Ces décisions restent distinctes de la gestion du modèle.
- **Modèles → Propositions d'évolution IA** : lancer l'analyse des décisions de la version courante, puis revoir la proposition avant de créer une nouvelle version.

Une configuration invalide, un secret inaccessible, un échec du fournisseur ou une réponse invalide sont signalés sans créer de modèle de remplacement ni appliquer silencieusement une modification.

Le [test fournisseur réel](docs/02_Architecture.md#39272-api-ia) est facultatif, marqué `integration` et `ai_live`, et exclu par défaut. Il utilise une instruction synthétique et peut entraîner des frais ; la configuration et le secret doivent être accessibles depuis le processus qui lance le test.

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
- [Assistance IA](docs/02_Architecture.md#39272-api-ia) — fournisseurs, secrets, Structured Outputs et test réel facultatif.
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
