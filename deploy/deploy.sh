#!/usr/bin/env bash
# Put a published version of the site live, on the server: bash deploy/deploy.sh <commit>
set -euo pipefail
cd "$(dirname "$0")/.."
export IMAGE_TAG="${1:?usage: bash deploy/deploy.sh <full commit id>}"
# wait if a refresh is running: both lock the repository folder
exec 9<.
flock 9

previous=$(sed -n 's/^IMAGE_TAG=//p' .env)
git pull --ff-only
docker compose pull --quiet api web # stops here, changing nothing running, if the commit has no images
echo "replacing ${previous:-locally built images}"

docker compose up --detach --no-build --wait
docker compose restart caddy # picks up changes to the Caddyfile
curl --fail --silent --show-error --retry 30 --retry-delay 2 --retry-all-errors \
    --output /dev/null http://127.0.0.1:3000

# only a version that works is remembered, for the hourly refresh and for restarts
sed -i '/^IMAGE_TAG=/d' .env
sed -i '$a\' .env # ends the last line, if it was added by hand without a line break
echo "IMAGE_TAG=$IMAGE_TAG" >>.env
docker image prune --all --force # removes the old images, to save disk
echo "deployed $IMAGE_TAG"
