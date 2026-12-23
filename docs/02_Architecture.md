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

Le socle interne propose un connecteur compatible avec l'API Chat Completions d'OpenAI et un connecteur Anthropic natif. Les parcours de création et d'évolution appellent l'API IA à la demande ; aucun appel n'est effectué automatiquement et l'IA est désactivée par défaut.

Monter le fichier YAML en lecture seule sous `/etc/concordia/config.yml`. La section `ai` peut être absente. Exemple pour un service compatible OpenAI :

```yaml
ai:
  enabled: true
  provider: openai_compatible
  base_url: https://example.invalid/v1/
  model: nom-du-modele
  timeout_seconds: 30
  max_output_tokens: 2048
  secret:
    environment: CONCORDIA_AI_API_KEY
```

Le secret peut aussi être lu depuis un fichier monté avec `secret: {file: /run/secrets/concordia-ai}`. Utiliser une seule source ; le YAML ne doit pas contenir le secret lui-même. Pour Ollama local sans authentification, omettre `secret` et configurer son URL accessible depuis le conteneur. Pour Anthropic, utiliser `provider: anthropic` et un secret ; `base_url` est facultative. Protéger les connexions aux services distants par HTTPS.

Les parcours retournent une proposition ou un avertissement : IA désactivée, configuration invalide, secret absent, délai dépassé, service indisponible, authentification refusée, limite atteinte, erreur du fournisseur ou réponse invalide. Lorsque la validation métier échoue, l'avertissement contient les diagnostics localisés affichés dans l'interface. Le modèle proposé est validé avant présentation ; il n'est jamais enregistré automatiquement. Les fournisseurs compatibles peuvent prendre en charge des sous-ensembles différents de l'API : leur compatibilité effective dépend du modèle et du service.

Si la validation métier d'une proposition échoue, une seule demande de correction est envoyée au fournisseur avec la proposition, les diagnostics et le contexte initial. Elle peut entraîner des frais supplémentaires et transmet à nouveau les données du contexte. La proposition corrigée est soumise aux mêmes validations ; en cas de nouvel échec, ses diagnostics sont retournés sans enregistrement.

Les deux parcours de proposition utilisent les Structured Outputs du connecteur compatible OpenAI : `response_format` de type `json_schema`, avec `strict: true`. Le schéma impose les clés `document` et `explanation` ainsi que la structure du modèle. Les dictionnaires à clés libres (`parameters` des règles et opérations, agrégations `grouping.left` et `grouping.right`, et `test_report`) sont transportés en chaînes JSON puis décodés avant les validations métier locales ; le modèle présenté et enregistré conserve son format habituel. Le schéma strict impose aussi les champs optionnels, avec `null` ou leur valeur par défaut. Anthropic conserve son connecteur textuel et reçoit les mêmes instructions de format dans le prompt, sans garantie de schéma côté fournisseur. Un fournisseur compatible OpenAI qui refuse les Structured Outputs produit une erreur explicite, sans nouvelle tentative en mode libre. Les appels génériques sans schéma restent inchangés.

Un test d'intégration facultatif permet de vérifier le fournisseur configuré avec une instruction synthétique. Il est exclu des tests par défaut et peut entraîner des frais auprès du fournisseur. Définir les secrets requis séparément, puis indiquer le chemin du YAML accessible depuis le processus de test :

```bash
CONCORDIA_AI_TEST_CONFIG=/chemin/vers/config.yml \
  .venv/bin/python -m pytest -m "integration and ai_live" tests/core/test_ai_service.py
```

Sans `CONCORDIA_AI_TEST_CONFIG`, le test est ignoré ; une configuration invalide, un service en échec ou une réponse vide font échouer le test.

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
