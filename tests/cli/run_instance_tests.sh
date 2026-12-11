#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python="${PYTHON:-$repo_root/.venv/bin/python}"

# Vérifier que l'interpréteur Python est disponible et exécutable
if [[ ! -x "$python" ]]; then
    printf 'Interpréteur Python introuvable ou non exécutable: %s\n' "$python" >&2
    exit 1
fi

# Vérifier que le script n'est pas exécuté avec sudo ou en tant que root
if [[ "${EUID}" -eq 0 || -n "${CONCORDIA_ORIGINAL_UID:-}" ]]; then
    printf 'Lance ce script comme utilisateur standard, sans sudo.\n' >&2
    exit 1
fi

# Déterminer le moteur de conteneur à utiliser (Docker ou Podman)
if [[ -n "${CONTAINER_ENGINE:-}" ]]; then
    engine="$CONTAINER_ENGINE"
elif command -v podman >/dev/null 2>&1; then
    engine="podman"
elif command -v docker >/dev/null 2>&1; then
    engine="docker"
else
    printf 'Docker ou Podman est requis.\n' >&2
    exit 1
fi

# Vérifier que le moteur de conteneur est disponible et exécutable
if ! command -v "$engine" >/dev/null 2>&1; then
    printf 'Moteur de conteneur introuvable: %s\n' "$engine" >&2
    exit 1
fi

if [[ ! -f "$repo_root/src/core/containerfile.core" ]]; then
    printf 'Containerfile introuvable dans src/core.\n' >&2
    exit 1
fi

# Vérifier que le Containerfile de base est présent
temp_dir="$(mktemp -d "${TMPDIR:-/tmp}/concordia-instance-tests.XXXXXX")"
chmod 700 "$temp_dir"
container_name="concordia-integration-${UID}-${BASHPID}-${RANDOM}"
if [[ -n "${CONCORDIA_TEST_IMAGE:-}" ]]; then
    image_tag="$CONCORDIA_TEST_IMAGE"
    image_owned=false
else
    image_tag="localhost/concordia-integration:${UID}-${BASHPID}-${RANDOM}"
    image_owned=true
fi
container_created=false

cleanup() {
    # Nettoyage des ressources en cas de sortie du script
    local status=$?
    trap - EXIT INT TERM
    if [[ "$container_created" == true ]]; then
        "$engine" rm --force "$container_name" >/dev/null 2>&1 || true
    fi
    if [[ "$image_owned" == true ]]; then
        "$engine" image rm "$image_tag" >/dev/null 2>&1 || true
    fi
    rm -rf -- "$temp_dir"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Créer la table de santé des ports pour l'affichage
existing_container="$("$engine" ps --all --filter "name=$container_name" --format '{{.Names}}')"
if [[ "$existing_container" == "$container_name" ]]; then
    printf 'Le nom de conteneur temporaire est déjà utilisé.\n' >&2
    exit 1
fi

read -r standard_token config_token < <(
    "$python" -c 'import secrets; print(secrets.token_urlsafe(32), secrets.token_urlsafe(32))'
)
keyring_service="concordia-cli-integration-${UID}-${BASHPID}-${RANDOM}"
env_file="$temp_dir/container.env"
umask 077
printf 'CONCORDIA_BEARER_TOKEN=%s\nCONCORDIA_CONF_BEARER_TOKEN=%s\nCONCORDIA_MIN_LEN_TOKEN=12\n' \
    "$standard_token" "$config_token" > "$env_file"
unset standard_token config_token

if [[ "$image_owned" == true ]]; then
    printf 'Construction de l’image Concordia avec %s...\n' "$engine"
    "$engine" build \
        --file "$repo_root/src/core/containerfile.core" \
        --tag "$image_tag" \
        "$repo_root/src/core" > "$temp_dir/build.log" 2>&1
else
    if ! "$engine" image inspect "$image_tag" >/dev/null 2>&1; then
        printf 'Image de test introuvable : %s\n' "$image_tag" >&2
        exit 1
    fi
    printf 'Utilisation de l’image Concordia existante : %s\n' "$image_tag"
fi

printf 'Démarrage du conteneur d’intégration...\n'
port_args=(
    --publish 127.0.0.1::39000
    --publish 127.0.0.1::39270
    --publish 127.0.0.1::39271
    --publish 127.0.0.1::39272
    --publish 127.0.0.1::39273
)
"$engine" run --detach \
    --name "$container_name" \
    --env-file "$env_file" \
    "${port_args[@]}" \
    "$image_tag" >/dev/null
container_created=true > "$temp_dir/run.log" 2>&1

declare -A mapped_ports=()
for container_port in 39000 39270 39271 39272 39273; do
    host_mapping="$("$engine" port "$container_name" "$container_port/tcp")"
    host_port="${host_mapping##*:}"
    if [[ ! "$host_port" =~ ^[0-9]+$ ]]; then
        printf 'Impossible de déterminer le port hôte pour %s/tcp.\n' "$container_port" >&2
        exit 1
    fi
    mapped_ports[$container_port]="$host_port"
done

"$python" - "$temp_dir/xdg-config/concordia-cli/config.json" \
    "${mapped_ports[39000]}" \
    "${mapped_ports[39270]}" \
    "${mapped_ports[39271]}" \
    "${mapped_ports[39272]}" \
    "${mapped_ports[39273]}" <<'PY'
import json
import sys
from pathlib import Path

config_path = Path(sys.argv[1])
config_path.parent.mkdir(parents=True, exist_ok=True)
config = {
    "addresses": {"core": "127.0.0.1", "cli": "127.0.0.1"},
    "ports": {
        "core": int(sys.argv[2]),
        "input": int(sys.argv[3]),
        "output": int(sys.argv[4]),
        "ia": int(sys.argv[5]),
        "config": int(sys.argv[6]),
    },
}
config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
PY

export CONCORDIA_INSTANCE_PORTS="${mapped_ports[39000]},${mapped_ports[39270]},${mapped_ports[39271]},${mapped_ports[39272]},${mapped_ports[39273]}"

if ! "$python" - <<'PY'
import time
from urllib.error import URLError
from urllib.request import urlopen

ports = tuple(int(port) for port in __import__("os").environ["CONCORDIA_INSTANCE_PORTS"].split(","))
deadline = time.monotonic() + 90
while time.monotonic() < deadline:
    try:
        for port in ports:
            with urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
                if response.status != 200:
                    raise URLError(f"health HTTP {response.status}")
        print("Les cinq APIs répondent.")
        raise SystemExit(0)
    except (OSError, URLError):
        time.sleep(1)
print("Délai dépassé en attendant les cinq APIs.", file=__import__("sys").stderr)
raise SystemExit(1)
PY
then
    exit 1
fi

export XDG_CONFIG_HOME="$temp_dir/xdg-config"
export CONCORDIA_KEYRING_SERVICE="$keyring_service"
export PYTHONPATH="$repo_root/src/cli/src${PYTHONPATH:+:$PYTHONPATH}"

cd "$repo_root"
"$python" -m pytest -v -m integration tests/cli/test_config/test_instance.py