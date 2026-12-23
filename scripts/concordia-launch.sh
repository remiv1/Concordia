#!/usr/bin/env bash

set -euo pipefail

FAIL=false
GUI=false
CORE=false

GUI_PORTS=()
GUI_VOLUMES=()
CORE_PORTS=()
CORE_VOLUMES=()

BOLD_RED="\033[1;31m"
RED="\033[0;31m"
BOLD_GREEN="\033[1;32m"
GREEN="\033[0;32m"
RESET="\033[0m"
BLACK_ON_WHITE="\033[30;47m"

source ./scripts/concordia.conf

launch() {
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

    # build run options with necessary flags and environment variables

    if [ "$CORE" = true ]; then
        RUN_OPTIONS=()
        if [ "$CORE_NAME" ]; then
            RUN_OPTIONS+=("--name" "$CORE_NAME")
        fi
        for CORE_PORT in "${CORE_PORTS[@]}"; do
            RUN_OPTIONS+=("-p" "$CORE_PORT")
        done
        for CORE_VOLUME in "${CORE_VOLUMES[@]}"; do
            RUN_OPTIONS+=("-v" "$CORE_VOLUME")
        done
        for CORE_ENV_FILE_ITEM in "${CORE_ENV_FILE[@]}"; do
            RUN_OPTIONS+=("--env-file" "$CORE_ENV_FILE_ITEM")
        done
        printf "\n\n${BLACK_ON_WHITE}  **  Launching Concordia Core...  **  ${RESET}\n"
        if ! LAUNCH_OUTPUT=$($ENGINE run --rm -d "${RUN_OPTIONS[@]}" "$CORE_IMAGE" 2>&1); then
            printf '%s\n' "$LAUNCH_OUTPUT" > launch-error.log
            printf "\n\n${BOLD_RED}Failed to launch Concordia Core. See launch-error.log for details.${RESET}\n\n"
            FAIL=true
        else
            printf "\n\n${BOLD_GREEN}Concordia Core launched successfully.${RESET}\n\n"
        fi
    fi

    # Reset run options for GUI to avoid carrying over CORE options
    if [ "$GUI" = true ]; then
        RUN_OPTIONS=()
        if [ "$GUI_NAME" ]; then
            RUN_OPTIONS+=("--name" "$GUI_NAME")
        fi
        for GUI_PORT in "${GUI_PORTS[@]}"; do
            RUN_OPTIONS+=("-p" "$GUI_PORT")
        done
        for GUI_VOLUME in "${GUI_VOLUMES[@]}"; do
            RUN_OPTIONS+=("-v" "$GUI_VOLUME")
        done
        for GUI_ENV_FILE_ITEM in "${GUI_ENV_FILE[@]}"; do
            RUN_OPTIONS+=("--env-file" "$GUI_ENV_FILE_ITEM")
        done
        printf "\n\n${BLACK_ON_WHITE}  **  Launching Concordia GUI...  **  ${RESET}\n"
        if ! LAUNCH_OUTPUT=$($ENGINE run --rm -d "${RUN_OPTIONS[@]}" "$GUI_IMAGE" 2>&1); then
            printf '%s\n' "$LAUNCH_OUTPUT" > launch-error.log
            printf "\n\n${BOLD_RED}Failed to launch Concordia GUI. See launch-error.log for details.${RESET}\n\n"
            FAIL=true
        else
            printf "\n\n${BOLD_GREEN}Concordia GUI launched successfully.${RESET}\n\n"
        fi
    fi

    if [ "$FAIL" = true ]; then
        exit 1
    else
        rm -f launch-error.log
    fi
}

launch "$@"