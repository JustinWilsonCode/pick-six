#!/usr/bin/env bash
# Commits whatever changed in picks/ and pushes it to main. Used by the Picks workflow.
set -euo pipefail

# never publish files the site can't read
python -c "from api.store import Store; store = Store(); [store.load(season) for season in store.seasons()]"

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add picks/
git diff --cached --quiet && exit 0
git commit -m "chore: refresh picks"
git pull --rebase
git push
