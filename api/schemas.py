"""The shape of each API response. FastAPI uses these to build the /docs page."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Status(BaseModel):
    status: str = Field(examples=["ok"])


class Error(BaseModel):
    detail: str


class Game(BaseModel):
    game_id: str = Field(examples=["2026_17_BAL_CIN"])
    season: int
    week: int
    kickoff: datetime
    away_team: str
    home_team: str
    away_team_name: str = Field(examples=["Baltimore Ravens"])
    home_team_name: str = Field(examples=["Cincinnati Bengals"])
    pick: str = Field(description="The team the model picks to win")
    confidence: float = Field(description="Chance the model gives its pick, 0 to 1")
    home_win_probability: float
    vegas_pick: str | None = Field(description="The favorite; empty if there is none")
    disagreement: bool = Field(description="The model and Vegas pick different winners")
    status: Literal["pending", "final"] = Field(description="pending until a score is in")
    away_score: int | None
    home_score: int | None
    winner: str | None = Field(description="Empty while pending, and for a tie")
    model_correct: bool | None
    vegas_correct: bool | None


class Factor(BaseModel):
    # NaN or infinity would be sent as null, so treat them as unusable
    model_config = ConfigDict(allow_inf_nan=False)

    factor: str = Field(examples=["team rating"])
    favors: str = Field(description="The team it pushed the model toward")
    push: float = Field(description="How hard it pushed, in log-odds. Not a percentage")


class TeamStats(BaseModel):
    """One team's numbers as they stood before the game.

    Ranks are among the teams playing that week, such as "5th of 32".
    """

    model_config = ConfigDict(allow_inf_nan=False)

    record: str = Field(examples=["10-5"])
    elo_rating: int = Field(description="Team strength rating; higher is better")
    elo_rank: str
    points_per_game_last_5: float
    points_allowed_per_game_last_5: float
    quarterback: str | None = Field(description="Empty if the starter had to be guessed")
    quarterback_rank: str | None = Field(description="By the model's own quarterback rating")


class GameStats(BaseModel):
    home: TeamStats
    away: TeamStats


class GameDetail(Game):
    spread_line: float | None = Field(
        description="Spread saved with the pick. Positive means the home team is favored"
    )
    qb_uncertain: bool = Field(description="A starting quarterback had to be guessed")
    made_at: datetime = Field(description="When the pick was made")
    explanation: str | None = Field(
        description="The pick in plain English, written by Claude. Empty if none is saved"
    )
    factors: list[Factor] | None = Field(
        description="What pushed the model, strongest first. Empty if none are saved"
    )
    stats: GameStats | None = Field(description="Both teams' numbers. Empty if none are saved")


class Totals(BaseModel):
    picks: int
    judged: int = Field(description="Finished games with a winner and a Vegas favorite")
    model_correct: int = Field(description="Out of judged")
    vegas_correct: int = Field(description="Out of judged")
    model_brier: float | None = Field(
        description="Brier score of the model's probabilities; lower is better. "
        "Empty until a game has a winner"
    )
    disagreements: int
    disagreements_judged: int
    model_correct_on_disagreements: int = Field(description="Out of disagreements_judged")
    vegas_correct_on_disagreements: int = Field(description="Out of disagreements_judged")


class WeekTotals(Totals):
    week: int


class SeasonRecord(BaseModel):
    season: int
    total: Totals
    weeks: list[WeekTotals]


class GameList(BaseModel):
    season: int
    week: int
    games: list[Game]
