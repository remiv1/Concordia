# Concordia

## Projet en cours de conception

> Ce dépôt explore la conception de Concordia, une plateforme de création, de test, de supervision et d'autonomisation progressive de modèles de rapprochement de données.
Les fonctionnalités et architectures décrites dans ce README constituent une cible de conception, et non la description d'un produit déjà réalisé. Elles sont susceptibles d'évoluer au fur et à mesure des expérimentations et de l'implémentation.

## Vision

De nombreux processus métier nécessitent de déterminer si des éléments provenant de sources différentes correspondent entre eux :

- rapprocher une facture et un paiement ;
- identifier deux représentations d'une même organisation ;
- réconcilier des écritures provenant de systèmes différents ;
- retrouver la transaction correspondant à une opération ;
- associer des enregistrements dont les identifiants, libellés ou formats diffèrent.

Ces problèmes peuvent aujourd'hui être abordés par des règles métier, des algorithmes de similarité, des traitements manuels ou, de plus en plus, par l'intelligence artificielle.

Concordia explore une autre approche : utiliser l'IA là où elle apporte de la valeur, mais capitaliser progressivement la connaissance acquise sous une forme déterministe, testable et maîtrisable.

L'objectif n'est donc pas de construire « une IA de rapprochement ».

L'objectif est de concevoir un produit dans lequel l'utilisateur peut définir ses propres modèles de rapprochement, les éprouver sur des cas connus, observer leur comportement réel, les corriger, puis leur accorder progressivement davantage d'autonomie.

## Idée directrice

Le principe envisagé peut être résumé ainsi :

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
  data[Données et Fichiers initiaux]
  ia{Assistance IA}
  draft[Modèle en DRAFT]
  deter{Moteur déterministe}
  decision[Décision explicable/automatisable]
  hv[Validation Humaine]
  cm{Connaissance métier}
  MD[Markdown]
  NR[Nouvelle règle]
  NV[Nouvelle Version du modèle]

  subgraph Création du modèle
    data --> ia --> draft
  end
  subgraph Utilisation du modèle
    draft -- Règles validées --> deter
    deter -- Cas couverts --> decision
    deter -. Cas hors règles .-> ia 
  end
  ia -.-> hv
  hv --> cm
  cm --> MD
  cm --> NR
  NR --> NV
```

L'IA peut ainsi intervenir au début et à la fin du processus, sans nécessairement intervenir dans le traitement courant des cas déjà maîtrisés.

## Le modèle de rapprochement

L'objet central envisagé dans Concordia n'est pas une IA ou un algorithme particulier. C'est le modèle de rapprochement.

Un utilisateur devrait à terme pouvoir construire un modèle décrivant :

- les sources qu'il souhaite rapprocher ;
- leurs structures et champs ;
- les correspondances entre ces champs ;
- les transformations et normalisations nécessaires ;
- les règles permettant d'établir une concordance ;
- les cas dans lesquels aucune concordance ne doit être établie ;
- les différents niveaux ou catégories de décision ;
- les mécanismes de classement éventuels ;
- les conditions nécessitant une intervention humaine ;
- les cas de test et résultats attendus ;
- les observations accumulées au cours de la vie du modèle.

Par exemple, un modèle pourrait chercher à rapprocher :

```text
Facture                         Paiement
────────                        ────────
supplier_name       ←→          counterparty
amount              ←→          amount
invoice_date        ←→          payment_date
reference           ←→          wording
iban                ←→          iban
```

et contenir des règles telles que :

```text
R1
IBAN identique
+ montant identique
→ concordance

R2
référence de facture retrouvée dans le libellé
+ montant identique
→ concordance

R3
nom normalisé équivalent
+ montant identique
+ date dans une tolérance définie
→ concordance
```

Ces exemples sont illustratifs. Concordia ne doit pas imposer une définition universelle de la concordance : le modèle créé par l'utilisateur doit la définir.

## Concevoir par les tests

Un principe central à explorer est de considérer les tests non seulement comme un outil de développement du logiciel Concordia, mais comme une composante du modèle métier lui-même. Avant qu'un modèle puisse être considéré comme fiable, l'utilisateur devrait pouvoir lui fournir des cas dont le résultat attendu est connu.

```text
Cas                               Résultat attendu
──────────────────────────────────────────────────
Facture 1524 / paiement X         MATCH
Facture 1525 / paiement Y         NO MATCH
Facture 1526 / paiements Z1,Z2    AMBIGU
```

Lorsqu'une règle, un seuil ou une transformation est modifié, le corpus pourrait être rejoué afin d'observer immédiatement les conséquences de la modification. À terme, Concordia pourrait notamment mesurer :

- les décisions correctes ;
- les faux positifs ;
- les faux négatifs ;
- les cas indéterminés ;
- les corrections humaines ;
- la couverture des règles déterministes ;
- la stabilité du modèle dans le temps.

Une modification du modèle ne devrait ainsi pas être jugée uniquement sur sa cohérence apparente, mais sur son comportement face aux cas connus.

## Cycle de vie envisagé

Le cycle de vie cible d'un modèle est actuellement envisagé autour de quatre états :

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
  draft[modèle en DRAFT - Brouillon]
  test[modèle en TEST]
  surveillance[modèle en SURVEILLANCE]
  autonomie[modèle en AUTONOMIE]
  draft --> test
  test --> surveillance
  surveillance --> autonomie
```

Ces états restent à préciser au cours de la conception.

### Draft

Le modèle est en construction.
L'utilisateur peut notamment définir ou modifier :

- les sources ;
- les mappings ;
- les transformations ;
- les règles ;
- les tests ;
- les politiques de décision.

Une assistance IA pourrait éventuellement aider à construire un premier modèle à partir d'un échantillon de données.

### Test

Le modèle est exécuté sur un corpus de référence, un jeu de données aléatoire ou sur des données historiques.
L'objectif est de mesurer son comportement avant de lui permettre d'avoir un effet sur le processus métier réel.
Chaque évolution du modèle devrait pouvoir être confrontée aux versions précédentes.

### Surveillance

Le modèle intervient sur les données réelles, mais ses décisions sont encore observées ou validées.
Cette étape permet notamment de comparer :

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
  model[Décision du modèle]
  observed[Résultat effectivement constaté]
  confirmed[Confirmé]
  corrected[Corrigé]
  model --> observed
  observed --> confirmed
  observed --> corrected
```

Ces corrections constituent une information essentielle pour déterminer la fiabilité réelle du modèle.

### Autonomie (partielle)

Un modèle suffisamment éprouvé peut éventuellement traiter automatiquement les situations couvertes par ses règles déterministes. Autonomie ne signifie cependant pas liberté de décision hors du domaine connu. Même pour un modèle autonome, un classement ou une proposition sortant du périmètre de ses règles déterministes devrait être soumis à une validation humaine.

L'autonomie serait donc plutôt le droit d'appliquer automatiquement des connaissances déterministes suffisamment éprouvées. Elle ne constituerait pas un droit accordé à un système probabiliste d'improviser de nouvelles règles métier.

## Confiance et fiabilité

Concordia devra distinguer explicitement deux notions.

### Confiance

La confiance est une information produite par un modèle ou un mécanisme de classement :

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
  match[Match] --> confiance[Confiance : 98pc]
```

Elle indique ce que le mécanisme estime de sa propre conclusion.
Elle peut être utile pour classer des résultats ou faciliter la revue humaine.
Elle ne constitue cependant pas une preuve de fiabilité.
Un système peut se tromper fréquemment avec une confiance très élevée.

### Fiabilité observée

La fiabilité doit être déterminée extérieurement au mécanisme décisionnel, notamment à partir :

- du nombre de décisions observées ;
- du nombre de corrections a posteriori ;
- de la nature de ces corrections ;
- de leur évolution dans le temps ;
- éventuellement du type de règle ayant produit la décision.

Le passage d'un modèle vers davantage d'autonomie devrait donc être fondé principalement sur les résultats constatés, et non sur les niveaux de confiance que le modèle s'attribue.

La même logique devrait permettre une rétrogradation :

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
flowchart TD
  autonomie[AUTONOMIE]
  surveillance[SURVEILLANCE]
  autonomie -->|augmentation des corrections| surveillance
  autonomie -->|dérive des données| surveillance
  autonomie -->|comportement anormal| surveillance
```

L'autonomie serait ainsi un état réversible.

## Déterminisme comme cible

Concordia vise à privilégier le traitement déterministe dès lors qu'un comportement suffisamment bien compris peut être exprimé sous cette forme.

Cela pourrait inclure, selon les besoins :

- égalités ;
- normalisations ;
- expressions régulières ;
- dictionnaires ;
- tolérances numériques ;
- tolérances temporelles ;
- distances entre chaînes ;
- scores pondérés ;
- règles composites ;
- fonctions spécifiques et contrôlées.

Le déterminisme ne signifie donc pas nécessairement « égalité stricte ».

Il signifie surtout qu'une même version du modèle exécutée sur les mêmes données doit pouvoir produire un résultat reproductible et explicable.

## Place envisagée de l'IA

L'IA n'est pas envisagée comme le cœur obligatoire de Concordia, elle constitue plutôt une capacité optionnelle pouvant intervenir à différents endroits du cycle.

### IA en amont : assistance à la conception

À partir d'un premier lot de fichiers ou de données, une IA pourrait aider à :

- identifier les structures ;
- suggérer des mappings ;
- reconnaître des champs analogues ;
- identifier des clés candidates ;
- proposer des normalisations ;
- détecter des patterns ;
- suggérer des règles ;
- identifier des cas intéressants à transformer en tests.

Ces propositions resteraient des hypothèses de conception à valider. L'IA ne devrait pas pouvoir publier silencieusement ses propres règles dans un modèle en production.

### IA en aval : traitement des exceptions

Lorsqu'un cas n'est couvert par aucune règle déterministe, une assistance IA pourrait :

- analyser le cas ;
- classer plusieurs candidats ;
- interpréter de l'information non structurée ;
- proposer une explication ;
- suggérer une décision.

Cette proposition devrait rester soumise à une validation humaine lorsqu'elle sort du domaine déterministe validé.

### Apprendre des exceptions

Une ambition importante de Concordia est de ne pas traiter indéfiniment avec l'IA les mêmes situations déjà comprises.
Lorsqu'un humain valide un cas hors règles, un petit complément documentaire, potentiellement en Markdown, pourrait être associé au modèle ou une nouvelle règle déterministe pourrait être validée en conséquence.

Par exemple :

```markdown
## Cas observé
 
Décision validée : rapprochement avec la facture F-2027-184.
 
### Éléments déterminants
 
- même tiers ;
- même période ;
- le paiement correspond à la facture diminuée d'un avoir ;
- le libellé "REGUL" est utilisé dans cette situation.
 
### Généralisation
 
Ce comportement semble récurrent pour ce tiers.
 
### Proposition
 
Étudier une règle :
 
REGUL
+ même tiers
+ montant = facture - avoir
→ candidat au rapprochement
```

Cette connaissance pourrait avoir plusieurs devenirs :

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
flowchart TD
  validation[validation humaine]
  knowledge[connaissance métier]
  exception[exception]
  pattern[pattern observé]
  candidate[règle candidate]
  draft[nouvelle version en DRAFT]

  validation --> knowledge
  knowledge --> exception
  knowledge --> pattern
  knowledge --> candidate
  candidate --> draft
```

Une observation n'a donc pas vocation à devenir automatiquement une règle, elle peut rester simplement une connaissance utile au modèle.

### Une boucle d'amélioration

La cible pourrait ainsi être résumée par la boucle suivante :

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
  regle[RÈGLE]
  decision{DÉCISION}
  valid(Cas validé)
  ia[ASSISTANCE ÉVENTUELLE PAR IA]
  validation[VALIDATION HUMAINE]
  knowledge[CONNAISSANCE]
  candidate[RÈGLE CANDIDATE]
  tests[TESTS]
  draft[NOUVELLE VERSION DU MODÈLE]

  subgraph concor[Gestion Concordia]
    direction TB
    regle --> decision
    decision -->|Déterminisme OK| valid
  end
  subgraph n_deter[Hors règles]
    direction TB
    ia --> validation
    validation --> knowledge
    validation --> candidate
  end
  subgraph new_model[Nouveau Modèle]
    direction TB
    tests --> draft
  end
  decision -->|Hors déterminisme| n_deter
  n_deter -.-> new_model

```

L'objectif n'est donc pas nécessairement de rendre l'IA progressivement plus autonome. Il est plutôt de :

> transformer progressivement les situations comprises en connaissances explicites, testables et déterministes.

## Pourquoi cette approche ?

Plusieurs motivations structurent actuellement la réflexion autour de Concordia.

### Maîtrise de la consommation

Lorsqu'une règle déterministe suffit, il n'est pas nécessaire d'invoquer systématiquement un modèle d'IA. Si un modèle mature couvre une grande partie de son flux par des règles connues, les traitements plus coûteux peuvent être réservés aux exceptions.

Le taux de couverture déterministe pourrait ainsi devenir l'une des métriques importantes d'un modèle Concordia.

### Maîtrise des usages de l'IA

L'objectif est de pouvoir déterminer explicitement :

- si l'IA peut être utilisée ;
- à quel endroit ;
- pour quel usage ;
- sur quelles données ;
- avec quelles conséquences possibles.

Par exemple, une politique pourrait à terme permettre :

- ✓ suggérer un mapping
- ✓ proposer une règle
- ✓ analyser une exception
- ✓ rédiger une explication
- ✗ publier automatiquement une règle
- ✗ transformer une suggestion probabiliste en décision autonome hors du domaine déterministe

La gouvernance de l'IA deviendrait ainsi une propriété du fonctionnement du produit, et pas uniquement une règle documentaire externe.

### Maîtrise des dépendances

La connaissance produite au fil de l'utilisation devrait principalement être capitalisée dans les artefacts Concordia :

1. Modèles
2. Mappings
3. Transformations
4. Règles
5. Tests
6. Versions
7. Corrections
8. Observations
9. Documentation Markdown
10. Politiques

L'objectif est d'éviter que toute la connaissance métier soit enfermée dans un modèle d'IA, un jeu de prompts ou un fournisseur particulier. Une IA pourrait contribuer à construire cette connaissance sans en rester le dépositaire indispensable.

### Explicabilité

Une décision déterministe devrait pouvoir être reliée à :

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
    model[Modèle]
    version[Version]
    rule[Règle]
    data[Données utilisées]
    result[Résultat]

    model --> version
    version --> rule
    rule --> data
    data --> result
```

Une décision passée devrait idéalement rester explicable même après l'évolution ultérieure du modèle. Cela implique notamment de réfléchir à l'immutabilité des versions utilisées pour les décisions historiques.

### Résilience

L'indisponibilité d'un service IA ne devrait pas nécessairement bloquer les traitements déjà maîtrisés. Une cible possible serait :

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
  ia[IA]
  available{Disponible ?}
  assisted[Exceptions assistées]
  ht[Traitement humain]
  deterministic[Moteur déterministe]
  
  ia --> available
  available -->|oui| assisted
  available -->|non| ht
  assisted --> deterministic
  ht --> deterministic
```

## Principes envisagés

À ce stade de la réflexion, Concordia s'oriente vers quelques principes.

1. Model-first
  L'objet métier central est le modèle de rapprochement, et non une technologie particulière de rapprochement.
2. Evidence-driven
  La maturité d'un modèle doit être fondée sur son comportement réellement observé, notamment les corrections apportées à ses décisions.
3. Human-validated learning
  Une situation nouvelle peut enrichir le modèle, mais sa transformation en connaissance métier puis en règle doit rester contrôlée.
4. Deterministic when known
  Une situation suffisamment comprise devrait pouvoir devenir une règle explicite plutôt que nécessiter indéfiniment une nouvelle inférence.
5. AI when useful
  L'IA peut assister la conception, l'analyse des exceptions et l'évolution des modèles sans devenir une dépendance systématique de toutes les décisions.
6. Autonomy is earned and reversible
  L'autonomie doit résulter des performances observées et pouvoir être retirée lorsque le comportement du modèle se dégrade.

## Concepts métier à explorer

Le modèle de domaine n'est pas encore stabilisé. Les concepts suivants constituent actuellement des candidats, et non une API définitive :

```text
MatchingModel
ModelVersion

Source
Schema
Field
FieldMapping

Transformation
Rule
Determinator
DecisionPolicy

TestCase
TestSuite
TestRun

Decision
Match
Candidate
Exception

HumanReview
Correction
Observation

Confidence
ReliabilityMetrics

KnowledgeNote
RuleProposal

Promotion
Demotion
ModelState
```

Un travail important du projet sera justement de déterminer lesquels de ces concepts doivent exister comme objets de premier niveau et lesquelles de leurs responsabilités doivent être séparées.

## Métriques potentielles

Plusieurs métriques semblent particulièrement intéressantes pour qualifier un modèle :

| Métrique | Question |
| --- | --- |
| Couverture déterministe | Quelle part du flux est traitée par des règles connues ? |
| Taux de correction | Quelle part des décisions observées est ensuite corrigée ? |
| Volume observé | Sur combien de décisions la fiabilité est-elle évaluée ? |
| Faux positifs | Combien de rapprochements incorrects ont été produits ? |
| Faux négatifs | Combien de rapprochements réels n'ont pas été trouvés ? |
| Cas hors règles | Quelle part du flux nécessite encore une intervention ? |
| Intervention humaine | Quelle proportion nécessite une validation ? |
| Usage IA | Pour quelle proportion des cas l'IA est-elle sollicitée ? |
| Dérive | Le comportement évolue-t-il dans le temps ? |

Ces métriques devront être précisées selon les cas d'usage. Un faux positif peut, par exemple, être nettement plus coûteux qu'un faux négatif dans certains processus métier.

## État du projet

Concordia est actuellement un projet en cours d'élaboration. Ce dépôt doit permettre de passer progressivement :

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
  idea[Idée]
  model[Modèle conceptuel]
  spec[Spécifications]
  tests[Tests]
  proto[Prototypes]
  impl[Implémentation]

  subgraph Création
    direction TB
    idea --> model
    model --> spec
    spec --> tests
  end
  subgraph Réalisation
    direction TB
    proto --> impl
  end
  Création --> Réalisation
```

Le contenu de ce README décrit donc la direction actuellement envisagée, et non l'état fonctionnel du logiciel. En particulier :

- le modèle de domaine reste à stabiliser ;
- les états du cycle de vie restent à formaliser ;
- les critères de promotion et de rétrogradation restent à définir ;
- le langage de règles reste à concevoir ;
- le modèle de connaissance Markdown reste à expérimenter ;
- les mécanismes d'intégration IA restent à définir ;
- les métriques doivent être éprouvées sur des cas réels ;
- les choix d'architecture technique ne sont pas considérés comme définitifs.

Les premières implémentations pourront volontairement couvrir seulement une petite partie de cette cible.

## Direction

Une formulation possible de l'ambition de Concordia serait :

> Concordia vise à permettre de construire des modèles de rapprochement qui commencent par observer, sont éprouvés par les tests et la validation humaine, puis deviennent progressivement déterministes et autonomes sur les situations qu'ils ont démontré savoir traiter.

L'IA peut aider à comprendre ce que Concordia ne sait pas encore déterminer.

La connaissance acquise doit ensuite, lorsque cela est possible, pouvoir devenir explicite, testable, versionnée et reproductible.

En ce sens, le succès d'un modèle Concordia ne se mesurerait pas à la quantité d'IA qu'il utilise, mais à sa capacité à maîtriser son domaine de décision et à savoir reconnaître ce qui en sort.

## Arborescence (au 01/12/2026)

```text
.
├── docs
│   ├── 00_DevelopLine.md
│   ├── 01_Definitions.md
│   ├── 02_Architecture.md
│   └── interfaces
│       ├── cli
│       │   └── 10_cli.md
│       └── gui
│           └── 20_gui.md
├── LICENSE
├── pyrightconfig.json
├── README.md
├── src
│   ├── cli
│   │   └── __init__.py
│   ├── core
│   │   ├── api_ai
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   └── start-ai.sh
│   │   ├── api_conf
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   └── start-conf.sh
│   │   ├── api_core
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   └── start-core.sh
│   │   ├── api_input
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   └── start-input.sh
│   │   ├── api_output
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   └── start-output.sh
│   │   ├── conf
│   │   │   ├── api.py
│   │   │   └── __init__.py
│   │   ├── containerfile.core
│   │   ├── entrypoint.sh
│   │   ├── exc
│   │   │   ├── api.py
│   │   │   └── __init__.py
│   │   ├── pyproject.toml
│   │   ├── requirements.txt
│   │   ├── security
│   │   │   ├── __init__.py
│   │   │   └── main.py
│   │   └── supervisor
│   │       └── supervisord.conf
│   └── ui
│       ├── api_ui
│       │   └── __init__.py
│       └── containerfile.ui
├── tests
│   ├── cli
│   └── core
│       ├── conftest.py
│       ├── test_conf.py
│       └── test_health_routes.py
└── TODO
```

## **Avertissement**

Ce README est un document préparatoire. Il décrit une vision produit et une cible d'architecture destinées à guider les premières expérimentations. L'existence d'une fonctionnalité dans ce document ne signifie pas qu'elle est actuellement implémentée.
À mesure que le projet progressera, ce README évoluera pour distinguer clairement :

- ce qui relève de la vision ;
- ce qui est spécifié ;
- ce qui est expérimental ;
- ce qui est effectivement implémenté ;
- ce qui est considéré comme stable.
