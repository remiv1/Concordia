#!/usr/bin/env bash
set -euo pipefail

BOLD_RED="\033[1;31m"
RED="\033[0;31m"
BOLD_GREEN="\033[1;32m"
GREEN="\033[0;32m"
RESET="\033[0m"
BLACK_ON_WHITE="\033[30;47m"

FAIL=false
GUI=false
CORE=false

source ./scripts/concordia.conf
CORE_CONTAINERFILE="./src/core/containerfile.core"
GUI_CONTAINERFILE="./src/ui/containerfile.ui"

build() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --gui)
                GUI=true
                shift
                ;;
            --core)
                CORE=true
                shift
                ;;
            --all)
                CORE=true
                GUI=true
                shift
                ;;
            *)
                echo "Unknown option: $1"
                exit 1
                ;;
        esac
    done

    # Verification of the container engine
    if command -v "podman" &> /dev/null; then
        ENGINE="$CONTAINER_ENGINE"
    elif command -v "docker" &> /dev/null; then
        ENGINE="$CONTAINER_ENGINE"
    else
        echo "Error: No container engine found."
        exit 1
    fi

    if [ "$CORE" = true ]; then
        printf "\n\n${BLACK_ON_WHITE}  **  Building Concordia Core...  **  ${RESET}\n"
        if ! BUILD_OUTPUT=$($ENGINE build -f "$CORE_CONTAINERFILE" -t "$CORE_IMAGE" ./src/core 2>&1); then
            printf '%s\n' "$BUILD_OUTPUT" > build-error.log
            printf "\n\n${BOLD_RED}Failed to build Concordia Core. See build-error.log for details.${RESET}\n\n"
            FAIL=true
        else
            printf "\n\n${BOLD_GREEN}Concordia Core built successfully.${RESET}\n"
        fi
    fi

    if [ "$GUI" = true ]; then
        printf "\n\n${BLACK_ON_WHITE}  **  Building Concordia GUI...  **  ${RESET}\n"
        if ! BUILD_OUTPUT=$($ENGINE build -f "$GUI_CONTAINERFILE" -t "$GUI_IMAGE" ./src/ui 2>&1); then
            printf '%s\n' "$BUILD_OUTPUT" > build-error.log
            printf "\n\n${BOLD_RED}Failed to build Concordia GUI. See build-error.log for details.${RESET}\n\n"
            FAIL=true
        else
            printf "\n\n${BOLD_GREEN}Concordia GUI built successfully.${RESET}\n\n"
        fi
    fi

    if [ "$FAIL" = true ]; then
        exit 1
    else
        rm -f build-error.log
    fi
}

build "$@"