#!/bin/sh
set -eu

python - <<'PY'
import models.database.model
import models.database.bronze
import models.database.silver
import models.database.run
from conf.database import Base, engine

Base.metadata.create_all(bind=engine)
PY

# Lancement de supervisord
exec /usr/bin/supervisord \
    -n \
    -c /opt/concordia/supervisor/supervisord.conf