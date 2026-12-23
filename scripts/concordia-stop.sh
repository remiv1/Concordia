#!/usr/bin/env bash

set -euo pipefail

FAIL=false
GUI=false
CORE=false

BOLD_RED="\033[1;31m"
RED="\033[0;31m"
BOLD_GREEN="\033[1;32m"
GREEN="\033[0;32m"
RESET="\033[0m"
BLACK_ON_WHITE="\033[30;47m"

source ./scripts/concordia.conf

stop() {
    # Stop Concordia Core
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
        printf "\n\n${BLACK_ON_WHITE}  **  Stopping Concordia Core...  **  ${RESET}\n"
        if ! STOP_OUTPUT=$($ENGINE stop "$CORE_NAME" 2>&1); then
            printf '%s\n' "$STOP_OUTPUT" >> stop-error.log
            printf "\n\n${BOLD_RED}Failed to stop Concordia Core. See stop-error.log for details.${RESET}\n"
            FAIL=true
        else
            printf "\n\n${BOLD_GREEN}Concordia Core stopped successfully.${RESET}\n"
        fi
    fi

    if [ "$GUI" = true ]; then
        printf "\n\n${BLACK_ON_WHITE}  **  Stopping Concordia GUI...  **  ${RESET}\n"
        if ! STOP_OUTPUT=$($ENGINE stop "$GUI_NAME" 2>&1); then
            printf '%s\n' "$STOP_OUTPUT" >> stop-error.log
            printf "\n\n${BOLD_RED}Failed to stop Concordia GUI. See stop-error.log for details.${RESET}\n"
            FAIL=true
        else
            printf "\n\n${BOLD_GREEN}Concordia GUI stopped successfully.${RESET}\n"
        fi
    fi

    if [ "$FAIL" = true ]; then
        exit 1
    else
        rm -f stop-error.log
    fi
}

stop "$@"