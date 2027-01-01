# pick-six

Predicts NFL home-team wins, compares picks with the Vegas spread, and explains each pick. If there is a local `PLAN.md` (not committed), read it for the steps and decisions.

## Layout

- `ml/`: data download, features, training, prediction
- `api/`: FastAPI app (imports `ml`)
- `web/`: Next.js app
- `tests/`: pytest
- `deploy/`: files for the public server
- `docs/`: notes and screenshots
- `picks/`: saved weekly picks; never edit a game's row after kickoff. The Picks workflow commits them to `main`, so pull before working and don't commit them by hand
- `data/`, `models/`: downloaded data and the saved model (local only, not committed)

The old prototype is in `../NFL_Predictor`. Read from it, but don't change it.

## How we work

- The user must be able to explain all of the code. Keep it simple and explain what you did.
- Start each plan step in plan mode.
- Make one small change at a time, on its own branch.
- While building, if new or changed code lacks tests, have the `test-writer` agent add them.
- Use the `commit` skill for commits, pushes and PRs.

## Repository quality

This repo should look professional and organized to someone seeing it for the first time.

- Put files where the layout says. Keep the root clean.
- Use clear, consistent names.
- Don't commit scratch files, dead code, commented-out code or generated output. The exceptions are `picks/<season>-record.md` and `picks/<season>-explanations.json`, committed so visitors can see them and no explanation is paid for twice.
- Keep the README accurate as features change. Don't describe things that don't exist yet.
- Write commit messages and PR descriptions for an outside reader.

## Code rules

- Lint and format Python with Ruff. Tests must pass.
- Pin dependency versions.
- Secrets go in `.env`, which is never committed.
- Features use only games played before the one being predicted.
- Train on earlier games and test on later ones.
- The Vegas spread is never a model input.
- Report Brier score or log loss along with accuracy.
- The AI explains picks; it doesn't make them.
