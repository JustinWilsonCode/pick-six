#!/usr/bin/env bash
# Run once on a new Ubuntu server, from the cloned repository: bash deploy/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."

# 2 GB of swap (disk used as extra memory), so building the images doesn't run out
if [ ! -f /swapfile ]; then
    sudo fallocate -l 2G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
    sudo swapon /swapfile
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 docker-buildx
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER" # takes effect at the next login

# settings Docker Compose reads, kept on the server only. Each is added if missing and never
# replaced, so a database keeps the password it was created with.
(
    umask 077
    touch .env
    grep -q '^COMPOSE_FILE=' .env || echo 'COMPOSE_FILE=compose.yaml:compose.prod.yaml' >>.env
    grep -q '^POSTGRES_PASSWORD=' .env || echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" >>.env
)
chmod 600 .env

sudo docker compose up --detach --build

# every day at 10:00 UTC (early morning in the US), after the late games have final scores
echo "0 10 * * * $USER bash $PWD/deploy/refresh.sh >>$HOME/refresh.log 2>&1" |
    sudo tee /etc/cron.d/pick-six >/dev/null
