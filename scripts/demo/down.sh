#!/bin/sh
# Removes the demo containers (images are kept).
cd "$(dirname "$0")"
docker compose -f monitoring.yml down
docker compose -f shop.yml down
docker rm -f backup-job >/dev/null 2>&1 || true
