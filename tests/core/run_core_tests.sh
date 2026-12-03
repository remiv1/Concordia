#!/usr/bin/env bash
set -uo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python="${PYTHON:-$repo_root/.venv/bin/python}"

if [[ ! -x "$python" ]]; then
    printf 'Interpréteur Python introuvable ou non exécutable: %s\n' "$python" >&2
    exit 1
fi

if ! "$python" -m coverage --version >/dev/null 2>&1; then
    printf 'Le module Python coverage est requis. Installez requirements.test.txt.\n' >&2
    exit 1
fi

coverage_file="$(mktemp "${TMPDIR:-/tmp}/concordia-core-coverage.XXXXXX")"
trap 'rm -f -- "$coverage_file"' EXIT

cd "$repo_root" || exit 1

if COVERAGE_FILE="$coverage_file" "$python" -m coverage run \
    --branch \
    --source="$repo_root/src/core" \
    -m pytest -v "$repo_root/tests/core"; then
    test_status=0
else
    test_status=$?
fi

if COVERAGE_FILE="$coverage_file" "$python" -m coverage report --show-missing; then
    coverage_status=0
else
    coverage_status=$?
fi

if [[ "$test_status" -ne 0 ]]; then
    exit "$test_status"
fi

exit "$coverage_status"