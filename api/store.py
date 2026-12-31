"""Reads the saved picks and scores. Nothing here writes, downloads or predicts."""

import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
from pydantic import TypeAdapter

from api.schemas import Factor, GameDetail, GameStats
from ml.explain import saved_pick
from ml.record import saved_seasons, score
from ml.teams import TEAMS

ROOT = Path(__file__).resolve().parents[1]  # the repository folder
# these check saved JSON text against the response shapes
FACTORS = TypeAdapter(list[Factor])
STATS = TypeAdapter(GameStats)
PICK_COLUMNS = {
    "season",
    "week",
    "game_id",
    "kickoff",
    "away_team",
    "home_team",
    "pick",
    "home_win_probability",
    "qb_uncertain",
    "spread_line",
    "made_at",
}


class NotReady(Exception):
    """The picks or games file is missing or can't be read."""


class Store:
    def __init__(self, picks_dir=ROOT / "picks", data_dir=ROOT / "data"):
        self.picks_dir = Path(picks_dir)
        self.data_dir = Path(data_dir)

    def seasons(self):
        seasons = saved_seasons(self.picks_dir)
        if not seasons:
            raise NotReady("no saved picks")
        return seasons

    def games(self, season):
        """A season's picks with results, checked and in kickoff order."""
        return self.load(season)[1]

    def load(self, season):
        """A season as a checked table, for counting, and as a list of games."""
        try:
            picks = self.read_picks(season)
            scores = self.read_scores()
            if picks.empty or not PICK_COLUMNS <= set(picks.columns):
                raise ValueError("the picks file is empty or missing columns")
            rows = score(picks, scores).sort_values(["kickoff", "game_id"])
            explanations = self.explanations(season)
            # checking every value here means a damaged file is "not ready", not a crash
            games = []
            for row in rows.to_dict("records"):
                extras = {
                    "explanation": current_text(explanations, row),
                    "factors": saved_json(FACTORS, row.get("factors")),
                    "stats": saved_json(STATS, row.get("stats")),
                }
                games.append(GameDetail.model_validate(to_record(row) | extras))
            return rows, games
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise NotReady(f"the {season} picks or games file can't be read") from error

    def read_picks(self, season):
        return pd.read_csv(self.picks_dir / f"{season}.csv")

    def read_scores(self):
        return pd.read_csv(self.data_dir / "games.csv")

    def explanations(self, season):
        """The season's saved explanations. They are extra, so a problem only hides them."""
        try:
            path = self.picks_dir / f"{season}-explanations.json"
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return saved if isinstance(saved, dict) else {}


def current_text(explanations, row):
    """A game's explanation, only if the saved pick is still the one it was written about."""
    try:
        entry = explanations[row["game_id"]]
        if entry["saved_pick"] == saved_pick(SimpleNamespace(**row)):
            text = entry["text"]
            return text if isinstance(text, str) else None
    except (AttributeError, KeyError, TypeError, ValueError):
        pass  # none saved, or the entry or the pick lacks what is needed
    return None


def saved_json(shape, text):
    """A value saved as JSON text in the picks file, or None if it isn't usable."""
    try:
        return shape.validate_json(text)
    except ValueError:  # blank, missing, damaged or not the expected shape
        return None


def to_record(row):
    """Turn one scored pick into the fields of api.schemas.GameDetail."""
    values = {name: None if pd.isna(value) else value for name, value in row.items()}
    winner = values["winner"]
    vegas = values["vegas"]
    for side in ["away", "home"]:
        code = values[f"{side}_team"]
        values[f"{side}_team_name"] = TEAMS.get(code, code)  # an unknown code stands as is
    values["vegas_pick"] = vegas
    values["disagreement"] = values.pop("disagree")
    values["status"] = "final" if values["played"] else "pending"
    values["model_correct"] = None if winner is None else values["pick"] == winner
    values["vegas_correct"] = None if winner is None or vegas is None else vegas == winner
    return values
