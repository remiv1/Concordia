#!/bin/sh
set -eu

exec uvicorn api_conf.main:get_app --host 0.0.0.0 --port 39273 --workers 1 --factory