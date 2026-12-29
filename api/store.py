"""Reads the saved picks and scores. Nothing here writes, downloads or predicts."""

from pathlib import Path

import pandas as pd

from api.schemas import GameDetail
from ml.record import saved_seasons, score

ROOT = Path(__file__).resolve().parents[1]  # the repository folder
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
            picks = pd.read_csv(self.picks_dir / f"{season}.csv")
            scores = pd.read_csv(self.data_dir / "games.csv")
            if picks.empty or not PICK_COLUMNS <= set(picks.columns):
                raise ValueError("the picks file is empty or missing columns")
            rows = score(picks, scores).sort_values(["kickoff", "game_id"])
            # checking every value here means a damaged file is "not ready", not a crash
            games = [GameDetail.model_validate(to_record(row)) for row in rows.to_dict("records")]
            return rows, games
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise NotReady(f"the {season} picks or games file can't be read") from error


def to_record(row):
    """Turn one scored pick into the fields of api.schemas.GameDetail."""
    values = {name: None if pd.isna(value) else value for name, value in row.items()}
    winner = values["winner"]
    vegas = values["vegas"]
    values["vegas_pick"] = vegas
    values["disagreement"] = values.pop("disagree")
    values["status"] = "final" if values["played"] else "pending"
    values["model_correct"] = None if winner is None else values["pick"] == winner
    values["vegas_correct"] = None if winner is None or vegas is None else vegas == winner
    return values
