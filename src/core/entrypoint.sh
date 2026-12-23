#!/bin/sh
set -eu

python - <<'PY'
import models.database.model
import models.database.bronze
import models.database.silver
import models.database.run
import models.database.ai_proposal
from conf.database import engine, initialize_database

initialize_database(engine)
PY

# Lancement de supervisord
exec /usr/bin/supervisord \
    -n \
    -c /opt/concordia/supervisor/supervisord.conf