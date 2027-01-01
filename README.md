# pick-six

[![CI](https://github.com/JustinWilsonCode/pick-six/actions/workflows/ci.yml/badge.svg)](https://github.com/JustinWilsonCode/pick-six/actions/workflows/ci.yml)

Predicts NFL game winners, shows where the model disagrees with Vegas, and explains each pick in plain English.

**Live at [picksixnfl.com](https://picksixnfl.com)**

![The week's picks, with disagreements with Vegas highlighted](docs/home.png)

![One game: the explanation and the factors behind the pick](docs/game.png)

## Roadmap

- [x] Project setup, linting, tests and CI
- [x] Move the prediction model into this repo
- [x] Predict upcoming games with a win probability
- [x] Compare picks with the Vegas spread
- [x] Serve predictions through an API
- [x] Explain each pick with the Claude API
- [x] Build the website
- [x] Package with Docker
- [x] Deploy to AWS
- [x] Make and publish picks automatically
- [x] Deploy automatically after every merge

## Tech stack

Python, pandas, scikit-learn, FastAPI, Postgres, Next.js, TypeScript, Tailwind CSS, Docker, AWS and GitHub Actions.

## Project layout

| Folder | Contents |
|---|---|
| `ml/` | Data download, features, training, prediction and explanations |
| `api/` | FastAPI app |
| `web/` | Next.js app |
| `picks/` | Saved weekly picks |
| `tests/` | pytest tests |
| `deploy/` | Files for the public server ([deployment](docs/deployment.md)) |
| `docs/` | Notes and screenshots |

## Run with Docker

The quickest way to see the site: `compose.yaml` runs the database, API and website together. With [Docker](https://docs.docker.com/get-started/get-docker/) running:

```bash
git clone https://github.com/JustinWilsonCode/pick-six.git
cd pick-six
docker compose up --build
```

Then open http://localhost:3000. The API is at http://127.0.0.1:8000/docs. Press Ctrl+C to stop, or run `docker compose down` from another terminal.

Each start downloads the current schedule and scores, so it needs an internet connection, and copies them into Postgres with the picks saved in `picks/`. The files remain the record; the database is rebuilt from them. After making new picks, or to copy them again while the site is running:

```bash
docker compose run --rm load
```

Making new picks and explanations is done with Python, as described below.

## Development

Requires Python 3.13.

```bash
git clone https://github.com/JustinWilsonCode/pick-six.git
cd pick-six
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Install the tools and run the checks:

```bash
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
pytest
```

The database tests are skipped unless `TEST_DATABASE_URL` points to a Postgres database they may overwrite.

## Data

Download the NFL data from [NFLverse](https://github.com/nflverse):

```bash
python -m ml.data
```

This writes to `data/`, which is not committed. The first run downloads about 500 MB. Later runs refresh only the games file and the last two seasons.

## Weekly picks

```bash
python -m ml.predict
```

This downloads new data, picks the winner of each game in the next week with a win probability, and saves the picks to `picks/`. A pick can change until shortly before its game, then it is locked. Each season's model is trained once, on all earlier seasons.

If a starting quarterback isn't listed, the team's last starter is used and the pick says so. Picking starts once a week's first game is within 15 days, and a game's pick is final two hours before its kickoff.

For the live site this runs by itself, twice a day, in a [GitHub Actions workflow](.github/workflows/picks.yml) that commits the picks, explanations and record.

## Explanations

Claude puts each pick into a few sentences. It is given only what the model used and each team's numbers, and it never makes the pick.

This needs a [Claude API](https://platform.claude.com) key, which is billed by use. Copy `.env.example` to `.env`, add the key, then run:

```bash
python -m ml.explain
```

This explains the latest week's games that haven't kicked off and saves the text to `picks/<season>-explanations.json`. A saved explanation is reused until its numbers change, so run `ml.predict` first. The API returns it with a game's details, and leaves it empty if the pick has changed since it was written.

## Record against Vegas

```bash
python -m ml.record
```

This compares the saved picks with the Vegas favorite, week by week, adds the model's Brier score, and lists the games where they disagree. See the [2026 record](picks/2026-record.md).

The comparison uses the spread saved with each pick, which can differ from the final line at kickoff. Running `ml.predict` closer to game time keeps it current.

## API

```bash
uvicorn api.main:app --reload
```

Then open http://127.0.0.1:8000/docs to see and try each endpoint. The API only reads the saved picks and scores, so run `ml.predict` or `ml.record` first to have data. It reads the files unless `DATABASE_URL` points to a Postgres database filled by `python -m api.load`, using the tables in [schema.sql](api/schema.sql).

| Endpoint | Returns |
|---|---|
| `GET /api/v1/games` | The latest week's picks; `?week=` for an earlier week |
| `GET /api/v1/games/{game_id}` | One game in detail: its explanation, the factors behind the pick and both teams' numbers |
| `GET /api/v1/record` | The season's record against Vegas |
| `GET /health` | Whether the service is running |
| `GET /ready` | Whether the data files can be read |

## Website

Needs Node.js 22.13 or later. Start the API as above, then in a second terminal:

```bash
cd web
npm ci
npm run dev
```

Open http://localhost:3000 to see each week's picks; click a game for the reasons behind it. The site also has the season record and a page about the model. The site expects the API at http://127.0.0.1:8000; to change that, copy `web/.env.example` to `web/.env.local`.

The checks are `npm run lint`, `npm run typecheck`, `npm test` and `npm run build`. The site loads team logos from ESPN; this repository holds no logo files, though they appear in the screenshots. This project is not affiliated with the NFL.

## Model

Test the model on past games (after downloading the data):

```bash
python -m ml.train
```

It trains on 1999-2022 and tests on games from 2023 to November 15, 2026:

| On 1,004 test games | Accuracy | Log loss | Brier score |
|---|---|---|---|
| This model (logistic regression) | 64.0% | 0.6226 | 0.2172 |
| Vegas favorite | 68.0% | | |

For log loss and Brier score, lower is better. The spread gives a favorite but no probability, so Vegas has neither.

The test uses the quarterbacks who actually started, while upcoming games rely on a listed or guessed starter, so live accuracy may be lower. The Vegas figure comes from the original project; the record above covers only picks made with this repository. The model does not beat Vegas, and it doesn't see the point spread. NFLverse sometimes revises past data, so a fresh download may give slightly different numbers. See [model selection](docs/model-selection.md) for how the model was chosen.

## License

[MIT](LICENSE)
