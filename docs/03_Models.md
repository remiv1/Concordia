# Modèles Concordia

Les modèles sont au centre du projet `Concordia`. C'est donc un pivot central du projet. Le modèle peut être créé par l'API, via la [CLI](./interfaces/cli/10_cli.md) ou la [GUI](./interfaces/gui/20_gui.md).

Via la GUI, c'est la responsabilité de `Concordia-GUI` de fournir une donnée construite suivant le modèle contractuel attendu par l'API.

Pour ce qui est de la CLI, un modèle de fichier `yaml` ou `json` (template) est fourni à l'utilisateur via la CLI afin de faciliter la création d'un fichier conforme et versionnable par la commande `concordia models template`.

Le template pourrait ressembler à ceci :

```yaml
model:
  id: null
  name: ""
  description: |
    Description de mon modèle
    Sur une ou plusieurs lignes
  version: "0.1.0" # Major.Minor.Patch
  status: DRAFT # DRAFT|TEST|SURVEY|AUTONOMOUS
  archived: false # true|false
  metadata:
    manager: "" # Name of the model manager
    author: "" # Name of the model author
    created_at: "" # Creation timestamp of the model
    updated_at: "" # Last update timestamp of the model

sources:
  left:
    name: ""
    description: ""
    fields:
      - name: ""
        type: "" # string|date|float|boolean|integer
  right:
    name: ""
    description: ""
    fields:
      - name: ""
        type: "" # string|date|float|boolean|integer

transformations: []

mapping:
  - left: ""
    right: ""

rules: []
tests: []
decision_policy: {}
```

Par la suite, une nouvelle fonctionnalité pourra être ajoutée pour permettre un chemin augmenté par l'IA pour générer un modèle complet à partir de simples indications textuelles via un fichier markdown ou un autre format textuel.

Les 4 états possibles d'un modèle sont :

| État | Description | Mutable | Production | Utilisable |
| --- | --- | --- | --- | --- |
| DRAFT | Le modèle est en cours de création et n'est pas encore prêt pour les tests ou l'utilisation. | Oui | Non | Non |
| TEST | Le modèle est en phase de test et peut être évalué pour sa validité et sa performance. | Oui | Non | Oui |
| SURVEY | Le modèle est en phase d'enquête ou de collecte de retours d'expérience. | Oui | Oui | Oui |
| AUTONOMOUS | Le modèle est considéré comme autonome et prêt pour une utilisation en production. | Non | Oui | Oui |
