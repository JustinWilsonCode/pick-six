# pick-six

[![CI](https://github.com/JustinWilsonCode/pick-six/actions/workflows/ci.yml/badge.svg)](https://github.com/JustinWilsonCode/pick-six/actions/workflows/ci.yml)

A web app that will predict NFL game winners, show where the model disagrees with Vegas, and explain each pick in plain English.

> **Status:** early development. The project structure and automated checks are in place; the prediction features are not built yet.

## Roadmap

- [x] Project setup, linting, tests and CI
- [ ] Move the prediction model into this repo
- [ ] Predict upcoming games with a win probability
- [ ] Compare picks with the Vegas spread
- [ ] Serve predictions through an API
- [ ] Explain each pick with the Claude API
- [ ] Build the website
- [ ] Package with Docker and deploy to AWS

## Planned tech stack

Python, pandas, scikit-learn, FastAPI, Next.js, Docker and AWS.

## Project layout

| Folder | Contents |
|---|---|
| `ml/` | Data download, features, training and prediction |
| `api/` | FastAPI app |
| `web/` | Next.js app |
| `tests/` | pytest tests |
| `docs/` | Notes and screenshots |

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

## Data

Download the NFL data from [NFLverse](https://github.com/nflverse):

```bash
python -m ml.data
```

This writes to `data/`, which is not committed. The first run downloads about 500 MB. Later runs refresh only the games file and the last two seasons.

## License

[MIT](LICENSE)
