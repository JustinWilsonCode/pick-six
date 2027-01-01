#!/usr/bin/env bash
# Bring the running site up to date: newly merged picks and newly finished games.
# It doesn't change which code is running; deploy.sh does that.
set -euo pipefail
cd "$(dirname "$0")/.."
# wait if a deploy is running: both lock the repository folder
exec 9<.
flock 9

date
git pull --ff-only
docker compose run --rm games # downloads the schedule and scores
# --no-deps: don't download a second time or touch the running database
docker compose run --rm --no-deps load # copies them and the picks into the database
