# Journal des modifications

## [1.0.1] - 2026-12-24

### Corrigé 1.0.1

- Prise en charge du BOM UTF-8 lors de l'import des fichiers CSV, sans modifier
  le comportement des fichiers UTF-8 sans BOM.

### Limite connue 1.0.1

- Les jeux Bronze déjà enregistrés restent inchangés. Un nouvel import d'un
  fichier identique peut réutiliser un jeu existant contenant le BOM.

## [1.0.0] - 2026-12-23

### Ajouté 1.0.0

- Import de données CSV, XLSX et JSON et gestion de modèles de rapprochement
  déclaratifs en YAML ou JSON.
- Rapprochement déterministe avec transformations, règles, scores et diagnostics.
- Exécution asynchrone, audit des transformations et export des résultats en
  CSV, JSON ou SQL.
- Revue humaine traçable des rapprochements ambigus.
- Interface graphique, CLI et API pour gérer les modèles et les exécutions.
- Assistance IA à la création et à l'évolution des modèles, avec validation
  humaine des propositions.
- Scripts de construction, de lancement et d'arrêt des instances.
