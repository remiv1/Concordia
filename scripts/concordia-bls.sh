#!/usr/bin/env bash
set -euo pipefail

STOP=false
BUILD=false
LAUNCH=false
CORE=false
GUI=false
OPERATIONS=()

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS] [TARGET]

Operations:
    -s, --stop       Stop the Concordia services
    -b, --build      Build container images
    -l, --launch     Launch the Concordia services

Targets:
    --core           Concordia Core service
    --gui            Concordia GUI service
    --all            All Concordia services

Examples:
    $(basename "$0") -s -b -l --all
    $(basename "$0") -b -l --core
    $(basename "$0") -s --gui
EOF
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        -s|--stop)
            STOP=true
            OPERATIONS+=("stop")
            shift
            ;;
        -b|--build)
            BUILD=true
            OPERATIONS+=("build")
            shift
            ;;
        -l|--launch)
            LAUNCH=true
            OPERATIONS+=("launch")
            shift
            ;;
        --core)
            CORE=true
            shift
            ;;
        --gui)
            GUI=true
            shift
            ;;
        --all)
            CORE=true
            GUI=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            printf 'Unknown option: %s\n' "$1" >&2
            usage >&2
            exit 1
            ;;
    esac
done

# validate operations
if [[ "$STOP" == false &&
      "$BUILD" == false &&
      "$LAUNCH" == false ]]; then
    printf 'No operation specified. Use -h for help.\n' >&2
    usage >&2
    exit 1
fi

# validate targets
if [[ "$CORE" == false && "$GUI" == false ]]; then
    printf 'No target specified. Use -h for help.\n' >&2
    usage >&2
    exit 1
fi

# Determine target arguments
TARGETS=()

if [[ "$CORE" == true && "$GUI" == true ]]; then
    TARGETS=("--all")
elif [[ "$CORE" == true ]]; then
    TARGETS=("--core")
else
    TARGETS=("--gui")
fi

# Execute operations in fixed order
for OPERATION in "${OPERATIONS[@]}"; do
    case "$OPERATION" in
        stop)
            "$SCRIPT_DIR/concordia-stop.sh" "${TARGETS[@]}"
            ;;
        build)
            "$SCRIPT_DIR/concordia-build.sh" "${TARGETS[@]}"
            ;;
        launch)
            "$SCRIPT_DIR/concordia-launch.sh" "${TARGETS[@]}"
            ;;
    esac
done

printf '\nConcordia operations completed successfully.\n'