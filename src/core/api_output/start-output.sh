#!/bin/sh
set -eu

exec uvicorn api_output.main:get_app --host 0.0.0.0 --port 39271 --workers 2 --factory