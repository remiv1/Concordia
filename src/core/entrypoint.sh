#!/bin/sh
set -eu

# Lancement de supervisord
exec /usr/bin/supervisord \
    -n \
    -c /opt/concordia/supervisor/supervisord.conf