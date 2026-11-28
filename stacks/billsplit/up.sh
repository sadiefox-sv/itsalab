#!/usr/bin/env bash
# Brings up the billsplit stack with secrets injected from Infisical (env prod).
# Use this instead of a bare `docker compose up`: the compose file holds no
# secret values and refuses to start without them (${VAR:?} guards).
set -euo pipefail
cd "$(dirname "$0")"
infisical run --env=prod -- docker compose up -d "$@"
