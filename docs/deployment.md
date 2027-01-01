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

The script adds swap, installs Docker, writes a `.env` file with a random database password, downloads the images, starts the site and schedules the hourly refresh. Log out and back in afterwards to use `docker` without `sudo`.

For another domain, add `SITE_ADDRESS=example.com` to `.env` and run `sudo docker compose up --detach`.

## Updating

**Picks and scores** update by themselves. Each hour [refresh.sh](../deploy/refresh.sh) pulls `main`, downloads the latest scores and reloads the database. To do it now:

```bash
bash deploy/refresh.sh
```

**Code changes** go live by themselves. Once the checks pass on `main`, [CI](../.github/workflows/ci.yml) publishes the API and website images to GitHub's container registry, tagged with the commit, and then runs [deploy.sh](../deploy/deploy.sh) on the server. The server builds nothing. To deploy by hand, use the full ID of a merge commit:

```bash
bash deploy/deploy.sh <full commit id>
```

If a deploy fails, run it again with the previous commit, which it prints as "replacing ...". To **roll back**, run it with an earlier merge commit. That changes the images; the Compose files and picks stay at the latest `main`. Only commits whose CI `images` job passed have images: the picks job's commits don't, and neither do commits from before images were published.

The images must be public so the server can download them without a password. Set that once for each package, under **Package settings**.

### How CI reaches the server

CI signs in to AWS with a short-lived token (OpenID Connect), so GitHub stores no AWS key or SSH key. The role it takes on can run commands on this server only, through AWS Systems Manager (it can also read the results of other commands in the account), and only the repository's `production` environment, limited to `main`, can use it. Those commands run as root, so anyone who can merge to `main` controls the server.

To set it up once:

1. In AWS CloudShell, run [aws-access.sh](../deploy/aws-access.sh) with the server's instance ID. For another repository, change `subject` in the script first.
2. In GitHub, create an environment named `production` that only `main` can deploy to.
3. Add the repository variables `AWS_ROLE_ARN` (the script prints it) and `INSTANCE_ID`.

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
