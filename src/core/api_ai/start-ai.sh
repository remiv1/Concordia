#!/bin/sh
set -eu

exec uvicorn api_ai.main:get_app --host 0.0.0.0 --port 39272 --workers 2 --factory