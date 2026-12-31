#!/usr/bin/env bash
# Bring the running site up to date: newly merged picks and newly finished games.
# It doesn't rebuild the images; after a code change, see docs/deployment.md.
set -euo pipefail
cd "$(dirname "$0")/.."

date
git pull --ff-only
docker compose run --rm games # downloads the schedule and scores
# --no-deps: don't download a second time or touch the running database
docker compose run --rm --no-deps load # copies them and the picks into the database
