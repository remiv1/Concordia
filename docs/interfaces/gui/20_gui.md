# GUI Interface

[Retour au README — État actuel](../../../README.md#etat-actuel)

L'interface Flask est indépendante du Core. Elle utilise HTMX pour filtrer et paginer les exécutions, actualiser un traitement en cours et modifier les formulaires sans recharger la page. Les formulaires fonctionnent aussi sans JavaScript.

Le thème suit par défaut la préférence du système. Le sélecteur **Thème** permet de choisir « Clair » ou « Sombre » ; ce choix est conservé dans le navigateur. « Système » rétablit le suivi automatique. Sans JavaScript, l'interface suit toujours la préférence du système.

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

Les ressources JavaScript de `src/ui/api_ui/static` sont organisées autour de `ui.js` : `file-preview.js` analyse les fichiers d'exemple, `run-files.js` gère les fichiers d'exécution, `tabs.js` les onglets et `editor.js` les transitions, résumés et erreurs HTMX. Les écouteurs restent délégués pour fonctionner après les remplacements HTMX. Dans `src/ui/styles`, `ui.scss` assemble les partiels de base, formulaires, éditeur et adaptation mobile dans l'ordre de la cascade.

Le jeton des APIs reste côté serveur. L'atelier local ne gère pas les comptes : ne pas l'exposer publiquement. En cas de déploiement partagé, le placer derrière un proxy avec authentification et HTTPS, et activer `CONCORDIA_UI_HTTPS=true`. Flask-WTF vérifie le jeton CSRF de la session pour `POST`, `PUT`, `PATCH` et `DELETE`, y compris via HTMX. Sans jeton valide, l'atelier renvoie `403` avant d'appeler un service. Si le formulaire est resté ouvert plus d'une heure sans être actualisé, recharger la page pour obtenir un nouveau jeton.

## Construire et utiliser un modèle

Dans **Modèles**, chaque carte regroupe les versions d'un même modèle. La version la plus récente est affichée directement ; les autres sont accessibles en dépliant **Autres versions**. Les statuts et les versions archivées restent visibles.

Sur une carte, **Créer une nouvelle version** ouvre l'éditeur avec le contenu de la dernière version, même archivée ou autonome. Dans **Autres versions**, on peut aussi reprendre le contenu d'une version antérieure. Le numéro de version et la maturité proposés sont calculés à partir de la dernière version, même si le contenu provient d'une version antérieure. Ils restent modifiables selon les règles du Core. La nouvelle version n'est pas archivée. La vérification contrôle également la transition sans enregistrer ; si une autre version a été créée entre-temps, rouvrir le parcours depuis la bibliothèque. Les anciennes versions restent conservées.

Une version archivée ou autonome s'ouvre en lecture seule. La dernière version autonome non archivée peut être archivée depuis cette vue ; une nouvelle version peut être créée depuis la version consultée.

Dans **Modèles**, choisir **Créer un modèle**. L'assistant guide la saisie en huit étapes. Le fil d'étapes en haut de page permet de revenir à tout moment sur une étape déjà saisie ; chaque passage conserve le brouillon, y compris les sections non affichées.

1. **Identité** : nom, description, auteur et responsable de l'auteur. L'identifiant et la première version sont générés automatiquement.
2. **Fichiers** : déposer (ou choisir) un fichier d'exemple CSV ou JSON pour chaque côté et nommer les sources. Le fichier est lu **uniquement par le navigateur** et n'est jamais envoyé au serveur : seules la liste des colonnes, quelques exemples et un type proposé sont conservés dans l'onglet (`sessionStorage`). Les CSV sont analysés sur leurs 5 premiers Mo (séparateur détecté parmi `,`, `;`, tabulation et `|`) ; les JSON (tableau d'objets) doivent faire moins de 20 Mo.
3. **Colonnes** : cocher les colonnes utiles et vérifier leur type. Une colonne peut aussi être ajoutée à la main, sans fichier.
4. **Préparation** : ajouter, au besoin, des transformations ordonnées. Choisir les colonnes d'entrée et une colonne de sortie, puis les opérations et leurs réglages. Un résumé présente la source, les entrées, la sortie et les étapes configurées. Pour une opération sur plusieurs colonnes, sélectionner les colonnes à modifier dans les étapes intermédiaires et une seule dans l'étape finale.
5. **Correspondances** : associer les colonnes de gauche et de droite qui décrivent la même information.
6. **Règles** : choisir comment comparer chaque correspondance.
7. **Décision** : ordonner les règles, leur attribuer un poids et fixer les seuils. Activer les rapprochements groupés si nécessaire, avec leurs tailles, sommes et seuils.
8. **Rapport de test** : choisir les indicateurs produits pendant la phase de test (répartition des décisions, part décidée par une règle bloquante, utilisation des règles, répartition des scores).

Les colonnes des deux fichiers, les transformations et leurs étapes, les correspondances, les règles et les étapes de décision sont présentées dans des onglets. Les boutons « + », « << » et « >> » permettent respectivement d'ajouter et de déplacer les éléments lorsque leur ordre est pertinent. Un pictogramme signale les étapes de décision qui arrêtent le traitement lorsqu'elles réussissent. Sans JavaScript, tous les panneaux restent accessibles.

**Vérifier le modèle** est disponible à chaque étape ; en cas d'erreur, l'assistant ouvre l'étape concernée. **Enregistrer le modèle** se trouve à la dernière étape (et à chaque étape lors d'une modification). L'éditeur n'exige ni YAML ni JSON. Le passage d'une étape à l'autre est animé par un glissement, désactivé si le système demande de réduire les animations.

Dans **Exécutions**, choisir un modèle et sa version pour afficher les deux sources, leurs descriptions et leurs zones de dépôt. La liste regroupe les versions utilisables non archivées sous chaque modèle, de la plus récente à la plus ancienne. Une version archivée ne peut pas être utilisée pour un nouveau run ou sa relance, mais ses résultats et audits restent consultables. Les fichiers CSV, Excel ou JSON sont transmis au lancement ; changer de modèle ou de version efface la sélection des fichiers. Sans JavaScript, valider le choix avec **Afficher les sources**. Ouvrir ensuite l'exécution pour suivre son état, examiner les décisions, auditer les deux sources ou télécharger le résultat en CSV, JSON ou SQL.

Dans un run terminé, ouvrir une proposition ambiguë pour la confirmer ou la rejeter et, si nécessaire, ajouter une justification. Une confirmation est refusée si une ligne est déjà utilisée par un autre rapprochement confirmé, automatique ou humain. Une décision peut être corrigée : chaque action reste dans l'historique avec sa date UTC. Si une autre décision a été enregistrée entre-temps, actualiser la page avant de recommencer. Les anciens résultats qui ne contiennent pas les données source nécessaires ne permettent pas une confirmation.

La proposition automatique, ses règles et ses scores restent inchangés. Les compteurs et les opérations non rapprochées tiennent compte de la dernière décision humaine ; les indicateurs du rapport de test décrivent les décisions automatiques. Les exports incluent les confirmations et conservent l'historique des décisions humaines. Aucun utilisateur individuel n'est identifié par l'atelier actuel.

Pour une exécution terminée dont le modèle figé était en état **TEST** ou **SURVEY**, le rapport activé présente les indicateurs sélectionnés sous forme de graphiques. Le téléchargement propose Markdown par défaut ou PDF. Les indicateurs portent sur les candidats publiés : décisions et meilleurs diagnostics sous le seuil, pas nécessairement tous les candidats évalués. L'utilisation d'une règle compte les candidats publiés pour lesquels son évaluation a été tentée, y compris lorsqu'elle n'était pas évaluable ; la part bloquante compte ceux dont une étape bloquante a arrêté l'évaluation. Lorsque les détails de score sont absents d'un ancien résultat, cette part est signalée comme indisponible.

La répartition des scores utilise les seuils propres à chaque candidat : au moins le seuil de validation, entre les seuils d'ambiguïté et de validation, ou sous le seuil d'ambiguïté. Les candidats historiques dont les seuils manquent sont comptés séparément. Les décisions sont triées par score exact décroissant ; leurs scores et les contributions de chaque étape sont affichés à deux décimales dans la page et les téléchargements. Une étape groupant plusieurs règles conserve une contribution commune ; une étape non évaluée ou un détail absent est indiqué explicitement. Les données détaillées des opérations restent dans la page et ne sont pas incluses dans le rapport téléchargé.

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

L'annulation est possible tant que le run est en attente. Si le worker l'a déjà pris, l'API renvoie un conflit (409). La reprise remet un run échoué, y compris un run annulé, en attente avec le même modèle figé, à condition que sa version reste utilisable.

Pour les résultats issus d'un run, l'audit rejoue le modèle figé à la soumission ; pour une préparation autonome, il utilise la version associée au jeu Silver et signale tout écart avec les données enregistrées. Les dates et décimaux de la trace sont sérialisés en texte pour préserver leur précision.
