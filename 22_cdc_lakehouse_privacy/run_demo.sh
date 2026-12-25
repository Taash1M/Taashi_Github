#!/usr/bin/env bash
# Start a clean local stack, run the demo, build the dbt models and stop the stack.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=src WAREHOUSE="${WAREHOUSE:-$PWD/warehouse}"
docker compose down --volumes --remove-orphans >/dev/null 2>&1 || true
docker compose up --build --detach --wait
trap 'docker compose down --volumes' EXIT
python -m cdc_lakehouse.demo "$@"
dbt build --project-dir dbt --profiles-dir dbt
