#!/bin/sh
set -eu

python - <<'PY'
# TODO Insérer l'initialisation de la base de données
PY

exec uvicorn api_core.main:get_app --host 0.0.0.0 --port 39000 --workers 4 --factory