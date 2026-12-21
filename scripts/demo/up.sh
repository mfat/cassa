#!/bin/sh
# Starts the demo containers shown in Cassa's screenshots:
# the "monitoring" and "shop" Compose stacks, plus a standalone
# backup-job that has run and exited 0.
set -e
cd "$(dirname "$0")"
docker compose -f monitoring.yml up -d
docker compose -f shop.yml up -d --build
docker rm -f backup-job >/dev/null 2>&1 || true
docker run --name backup-job restic/restic:0.17.3 version
