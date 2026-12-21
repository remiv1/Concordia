# GUI Interface

[Retour au README — État actuel](../../../README.md#etat-actuel)

L'interface Flask est indépendante du Core. Elle utilise HTMX pour filtrer et paginer les exécutions, actualiser un traitement en cours et modifier les formulaires sans recharger la page. Les formulaires fonctionnent aussi sans JavaScript.

## Démarrer l'atelier

Avec les services Core, Input et Output démarrés :

```bash
.venv/bin/python -m pip install -r src/ui/requirements.txt
npm --prefix src/ui ci --ignore-scripts
npm --prefix src/ui run build
# Définir CONCORDIA_BEARER_TOKEN (le même que celui des APIs) et CONCORDIA_UI_SECRET
# (une valeur aléatoire longue, propre à cette instance).
PYTHONPATH=src/ui .venv/bin/python -m flask --app api_ui.main:create_app run --port 39100
```

Ouvrir <http://127.0.0.1:39100>. En lancement direct, l'atelier contacte par défaut les APIs sur `127.0.0.1`, aux ports `39000`, `39270` et `39271`.

En conteneur, `127.0.0.1` désigne le conteneur UI, même si les ports des APIs sont publiés sur l'hôte. Le fichier d'exemple `src/ui/.env.example` configure `CONCORDIA_CORE_URL`, `CONCORDIA_INPUT_URL` et `CONCORDIA_OUTPUT_URL` pour joindre l'hôte via `host.containers.internal`. La tâche VS Code **Run UI** ajoute cet alias, comme dans la commande ci-dessous :

```bash
podman run --rm --name Concordia-UI -p 127.0.0.1:39100:39100 \
  --add-host=host.containers.internal:host-gateway \
  --env-file src/ui/.env.example ghcr.io/remiv1/concordia:gui
```

Les mêmes options fonctionnent avec Docker. Adapter les URL si les APIs sont hébergées ailleurs. L'image se construit avec `docker build -f src/ui/containerfile.ui src/ui`.

Le build compile le SCSS et embarque la version verrouillée de HTMX. L'image exécute ces étapes automatiquement ; le navigateur charge les ressources depuis l'atelier, sans CDN.

Le jeton des APIs reste côté serveur. L'atelier local ne gère pas les comptes : ne pas l'exposer publiquement. En cas de déploiement partagé, le placer derrière un proxy avec authentification et HTTPS, et activer `CONCORDIA_UI_HTTPS=true`. Flask-WTF vérifie le jeton CSRF de la session pour `POST`, `PUT`, `PATCH` et `DELETE`, y compris via HTMX. Sans jeton valide, l'atelier renvoie `403` avant d'appeler un service. Si le formulaire est resté ouvert plus d'une heure sans être actualisé, recharger la page pour obtenir un nouveau jeton.

## Construire et utiliser un modèle

Dans **Modèles**, choisir **Créer un modèle**. L'assistant guide la saisie en huit étapes. Le fil d'étapes en haut de page permet de revenir à tout moment sur une étape déjà saisie ; chaque passage conserve le brouillon, y compris les sections non affichées.

1. **Identité** : nom, description et responsables du modèle. L'identifiant et la première version sont générés automatiquement.
2. **Fichiers** : déposer (ou choisir) un fichier d'exemple CSV ou JSON pour chaque côté et nommer les sources. Le fichier est lu **uniquement par le navigateur** et n'est jamais envoyé au serveur : seules la liste des colonnes, quelques exemples et un type proposé sont conservés dans l'onglet (`sessionStorage`). Les CSV sont analysés sur leurs 5 premiers Mo (séparateur détecté parmi `,`, `;`, tabulation et `|`) ; les JSON (tableau d'objets) doivent faire moins de 20 Mo.
3. **Colonnes** : cocher les colonnes utiles et vérifier leur type. Une colonne peut aussi être ajoutée à la main, sans fichier.
4. **Préparation** : ajouter, au besoin, des transformations ordonnées. Choisir les colonnes d'entrée et une colonne de sortie, puis les opérations et leurs réglages. Pour une opération sur plusieurs colonnes, sélectionner les colonnes à modifier dans les étapes intermédiaires et une seule dans l'étape finale.
5. **Correspondances** : associer les colonnes de gauche et de droite qui décrivent la même information.
6. **Règles** : choisir comment comparer chaque correspondance.
7. **Décision** : ordonner les règles, leur attribuer un poids et fixer les seuils. Activer les rapprochements groupés si nécessaire, avec leurs tailles, sommes et seuils.
8. **Rapport de test** : choisir les indicateurs produits pendant la phase de test (répartition des décisions, part décidée par une règle bloquante, utilisation des règles, répartition des scores).

**Vérifier le modèle** est disponible à chaque étape ; en cas d'erreur, l'assistant ouvre l'étape concernée. **Enregistrer le modèle** se trouve à la dernière étape (et à chaque étape lors d'une modification). L'éditeur n'exige ni YAML ni JSON. Le passage d'une étape à l'autre est animé par un glissement, désactivé si le système demande de réduire les animations.

Dans **Exécutions**, lancer un rapprochement avec deux fichiers. Ouvrir ensuite l'exécution pour suivre son état, examiner les décisions, auditer les deux sources ou télécharger le résultat en CSV, JSON ou SQL.

Pour les modèles historiques, les rapports structurés non saisis dans l'interface sont conservés sans modification.

## Fonctions ajoutées par l'administrateur

Configurer `CONCORDIA_FUNCTIONS_MODULE` sur le Core et le worker avec le nom d'un module Python installé par l'administrateur. Aucun chargement de code n'est proposé dans le navigateur. Après redémarrage, `GET /model/operations` publie le catalogue et les schémas de paramètres dérivés des annotations.

```python
from typing import Literal


def ponctuer(texte: str, *, signe: Literal["!", "?"] = "!") -> str:
    """Ajoute un signe à la fin du texte."""
    return texte + signe


def meme_titre(gauche: str, droite: str, *, ignorer_casse: bool = True) -> bool:
    """Compare deux titres."""
    if ignorer_casse:
        return gauche.casefold() == droite.casefold()
    return gauche == droite


TRANSFORMATIONS = {"ponctuer": ponctuer}
RULES = {"meme_titre": meme_titre}
```

Fournir les deux registres (un registre peut être vide). Une transformation reçoit une valeur et retourne un scalaire compatible avec Concordia ; une règle reçoit les valeurs gauche puis droite et retourne un booléen. Les réglages supplémentaires sont nommés, intégralement annotés, et peuvent déclarer une valeur par défaut. Privilégier les scalaires, choix `Literal`, listes et objets Pydantic composés de ces types. Le résumé de la docstring est affiché dans la liste des opérations. Le Core valide également les réglages au moment de la validation du modèle et de l'exécution.

## États et audit

L'annulation est possible tant que le run est en attente. Si le worker l'a déjà pris, l'API renvoie un conflit (409). La reprise remet un run échoué, y compris un run annulé, en attente avec le même modèle figé.

Pour les résultats issus d'un run, l'audit rejoue le modèle figé à la soumission ; pour une préparation autonome, il utilise la version associée au jeu Silver et signale tout écart avec les données enregistrées. Les dates et décimaux de la trace sont sérialisés en texte pour préserver leur précision.
