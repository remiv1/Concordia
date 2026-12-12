#!/bin/sh
set -eu

python - <<'PY'
import models.database.model
import models.database.bronze
import models.database.silver
from conf.database import Base, engine

Base.metadata.create_all(bind=engine)
PY

exec uvicorn api_core.main:get_app --host 0.0.0.0 --port 39000 --workers 4 --factory