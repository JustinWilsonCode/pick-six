# Deployment

The public site is set up to run on one AWS EC2 server with Docker Compose.

```
visitor --HTTPS--> Caddy --> website --> API --> Postgres
```

Only Caddy accepts connections from the internet. [compose.prod.yaml](../compose.prod.yaml) adds it to the services in [compose.yaml](../compose.yaml).

## Set up a server

1. Launch an EC2 `t4g.small` in US East (Ohio) with Ubuntu 24.04 (Arm) and a 20 GB disk. Set its CPU credit mode to **Standard**, which avoids extra charges.
2. In its security group, allow port 22 from your own address only, and ports 80 and 443 from anywhere.
3. Give it an Elastic IP, and point the domain and `www` at that address with A records. In Cloudflare, set them to "DNS only".
4. Log in and run:

```bash
git clone https://github.com/JustinWilsonCode/pick-six.git
cd pick-six
bash deploy/setup.sh
```

The script adds swap, installs Docker, writes a `.env` file with a random database password, starts the site and schedules the hourly refresh. Log out and back in afterwards to use `docker` without `sudo`.

For another domain, add `SITE_ADDRESS=example.com` to `.env` and run `sudo docker compose up --detach`.

## Updating

**Picks and scores** update by themselves. Each hour [refresh.sh](../deploy/refresh.sh) pulls `main`, downloads the latest scores and reloads the database. To do it now:

```bash
bash deploy/refresh.sh
```

**Code changes** need the images rebuilt:

```bash
git pull --ff-only
docker compose up --detach --build
docker compose restart caddy   # picks up changes to the Caddyfile
docker image prune --force     # removes the old images, to save disk
```

If [setup.sh](../deploy/setup.sh) itself changed, such as the refresh schedule, run `bash deploy/setup.sh` again instead.

## Automatic picks

The [Picks workflow](../.github/workflows/picks.yml) runs twice a day on GitHub. It makes the next week's picks and explanations, updates the record and commits `picks/` to `main`. The server collects them within the hour.

- It needs a repository secret named `ANTHROPIC_API_KEY` (**Settings**, **Secrets and variables**, **Actions**). Set a spending limit on that key.
- To run it now: **Actions**, **Picks**, **Run workflow**.
- A failed run shows under **Actions**, and GitHub emails you about it if your notification settings allow. GitHub pauses schedules after 60 days with no repository activity, so check that it is on before a new season.
- Nobody reviews the picks before they are published.

## Checking on it

```bash
docker compose ps
docker compose logs --tail 50
```

The refresh writes to `~/refresh.log`.

## Cost and shutting down

The server, its disk and its public address cost roughly $18 a month, and the domain about $11 a year. Check current prices before launching.

To stop paying for the server, **terminate** the instance and then **release** the Elastic IP. A stopped instance still pays for its disk and address. Terminating deletes the server's data, which is all rebuilt from this repository by setting up again.
