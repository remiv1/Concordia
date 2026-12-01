#!/bin/sh
set -eu

exec uvicorn api_input.main:get_app --host 0.0.0.0 --port 39270 --workers 2 --factory