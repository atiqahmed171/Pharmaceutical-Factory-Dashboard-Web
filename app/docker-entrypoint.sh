#!/bin/sh
set -e
# First start: create the admin account and the AQUAT project (and, if SEED_DOCUMENTS=true, import and approve
# the tender documents in source-data/). Safe to run on every start: existing records are kept.
SEED_ARGS=""
[ "${SEED_DOCUMENTS:-false}" = "true" ] && SEED_ARGS="--documents --approve"
python -m server.seed $SEED_ARGS
exec uvicorn server.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
