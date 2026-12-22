# Contribuer à Concordia

Merci de votre intérêt pour le projet ! Toute participation est bienvenue :
signalement de problème, proposition d'amélioration, documentation ou code.
Merci de respecter le [code de conduite](CODE_OF_CONDUCT.md).

## Proposer une contribution

1. Vérifiez qu'une issue ou une pull request similaire n'existe pas déjà.
2. Ouvrez une issue pour décrire le problème ou l'amélioration envisagée.
   Pour une modification importante, discutez de l'approche avant de l'implémenter.
3. Créez une branche dédiée, réalisez une modification ciblée et mettez à jour
   la documentation concernée.
4. Exécutez les vérifications adaptées, puis ouvrez une pull request en
   indiquant l'issue associée et les résultats des tests.

Ne publiez pas de jetons, de données personnelles ou de données réelles dans
les exemples, journaux, issues ou pull requests. Utilisez des données fictives.

## Préparer l'environnement

La CI utilise Python 3.14. Depuis la racine du dépôt :

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.test.txt -e ./src/cli
```

La commande de la CLI est `concordia`, même si sa distribution Python
s'appelle `concordia-recon`.

## Vérifier les modifications

Les suites unitaires utilisent pytest. Lancez au minimum la suite concernée ;
la CI exécute les trois :

```bash
python -m pytest -v -m 'not integration' tests/core
python -m pytest -v -m 'not integration' tests/cli
python -m pytest -v -m 'not integration' tests/ui
```

Ajoutez ou adaptez les tests lorsque le comportement change et décrivez les
vérifications effectuées dans la pull request. Pour les tests d'intégration
CLI avec Docker ou Podman, consultez le [README](README.md#lancer-les-tests).

Suivez les conventions du code existant : annotations de type en Python,
commentaires et docstrings en français, et documentation mise à jour lorsque
l'utilisation change.

## Licence

Consultez la [licence du dépôt](LICENSE) avant de contribuer.
