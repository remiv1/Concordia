# Tests d’intégration CLI

Lancer les tests contre une instance réelle avec :

```bash
bash tests/cli/run_instance_tests.sh
```

Sous Windows, depuis PowerShell :

```powershell
.\tests\cli\run_instance_tests.ps1
```

Le script choisit Podman ou Docker automatiquement. Pour forcer le moteur :

```bash
CONTAINER_ENGINE=podman bash tests/cli/run_instance_tests.sh
```

En PowerShell :

```powershell
$env:CONTAINER_ENGINE = 'docker'
.\tests\cli\run_instance_tests.ps1
```

Prérequis : l’environnement `.venv`, Docker ou Podman opérationnel, un backend Keyring accessible pour l’utilisateur courant et des ports hôte éphémères libres. Exécuter en tant qu'utilisateur standard, sans `sudo`.

Le script construit l’image depuis `src/core/containerfile.core`, publie les ports conteneur sur des ports hôte aléatoires liés à `127.0.0.1`, génère des tokens éphémères, isole la configuration et utilise un namespace Keyring temporaire. Sous Bash, la configuration est isolée avec `XDG_CONFIG_HOME` ; sous Windows, le lanceur PowerShell redirige explicitement le stockage de configuration des tests. À la fin, il supprime uniquement le conteneur et l’image qu’il a créés ainsi que ses fichiers temporaires. Les tests se lancent avec le marqueur `integration`; ils ne font pas partie de l’exécution pytest standard.

La suite vérifie les cinq endpoints `/health`, la commande CLI `health`, la configuration temporaire affichée par `config cli show --json` et un aller-retour dans le namespace Keyring temporaire. L’authentification HTTP n’est pas testée : les routes métier protégées ne sont pas encore implémentées.
