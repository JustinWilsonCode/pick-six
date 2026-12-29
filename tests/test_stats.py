"""Tests for ml.stats, using a few made-up games."""

import json

import pandas as pd
import pytest
from test_features import SCHEDULE, write_data

from ml import stats
from ml.features import build_dataset

WEEKS = [1, 1, 2, 2, 3, 3]  # for the six 2024 games in SCHEDULE


@pytest.mark.parametrize(
    "number, text",
    [
        (1, "1st"),
        (2, "2nd"),
        (3, "3rd"),
        (4, "4th"),
        (11, "11th"),
        (12, "12th"),
        (13, "13th"),
        (21, "21st"),
        (32, "32nd"),
        (111, "111th"),
    ],
)
def test_ordinal(number, text):
    assert stats.ordinal(number) == text


def game(home, away, home_score, away_score, season=2025, week=1, **numbers):
    """One made-up dataset row. `numbers` overrides the pre-game columns."""
    row = {
        "game_id": f"{season}-{week}-{home}",
        "season": season,
        "week": week,
        "home_team": home,
        "away_team": away,
        "home_score": home_score,
        "away_score": away_score,
    }
    for side in ["home", "away"]:
        row |= {f"{side}_elo": 1500.0, f"{side}_qb_rating": 0.0}
        row |= {f"{side}_pf_roll": 20.0, f"{side}_pa_roll": 20.0}
    return row | numbers


def week_stats(*rows, season=2025, week=2):
    results = stats.pick_stats(pd.DataFrame(rows), season, week)
    return {game_id: json.loads(text) for game_id, text in results.items()}


def test_records_count_both_sides_and_show_ties_only_if_any():
    games = pd.DataFrame(
        [game("KC", "DAL", 20, 10), game("BUF", "KC", 17, 17), game("DAL", "BUF", 3, 30)]
    )

    assert stats.records(games) == {"KC": "1-0-1", "DAL": "0-2", "BUF": "1-0-1"}


def test_ranks_are_highest_first_among_this_weeks_teams_with_ties_shared():
    games = pd.DataFrame(
        [
            game("KC", "DAL", None, None, home_elo=1600.0, away_elo=1500.0),
            game("BUF", "PHI", None, None, home_elo=1500.0, away_elo=1400.0),
        ]
    )

    assert stats.ranks(games, "elo") == {
        "KC": "1st of 4",
        "DAL": "2nd of 4",
        "BUF": "2nd of 4",
        "PHI": "4th of 4",
    }


def test_each_side_gets_its_own_rounded_numbers():
    this_week = game(
        "KC",
        "DAL",
        None,
        None,
        week=2,
        home_elo=1550.6,
        home_pf_roll=24.25001,
        away_pa_roll=17.0,
        away_qb_rating=0.2,
        home_qb_name="Made Up",
        away_qb_name=None,  # the starter is our guess
    )

    sides = week_stats(this_week)["2025-2-KC"]

    assert sides["home"] == {
        "record": "0-0",
        "elo_rating": 1551,
        "elo_rank": "1st of 2",
        "points_per_game_last_5": 24.3,
        "points_allowed_per_game_last_5": 20.0,
        "quarterback": "Made Up",
        "quarterback_rank": "2nd of 2",
    }
    assert sides["away"]["quarterback"] is None
    assert sides["away"]["quarterback_rank"] is None  # nor their rank
    assert sides["away"]["points_allowed_per_game_last_5"] == 17.0


def test_records_use_only_finished_earlier_weeks_of_this_season():
    results = week_stats(
        game("KC", "DAL", 10, 0, season=2024, week=1),
        game("KC", "DAL", 20, 10, week=1),
        game("KC", "DAL", 0, 30, week=2),  # the game itself
        game("KC", "DAL", 0, 30, week=3),  # a later game
    )

    assert list(results) == ["2025-2-KC"]
    assert results["2025-2-KC"]["home"]["record"] == "1-0"
    assert results["2025-2-KC"]["away"]["record"] == "0-1"


def built_stats(folder, schedule, week, boost=None):
    """pick_stats for one 2024 week, built from the CSV files as ml.predict does."""
    folder.mkdir()
    write_data(folder, schedule, boost, week=WEEKS)
    return stats.pick_stats(build_dataset(folder, upcoming=(2024, week)), 2024, week)


def test_a_weeks_numbers_never_use_its_own_results_or_later_ones(tmp_path):
    played = SCHEDULE[:6]
    # the home team now loses every week 2 and 3 game by a lot
    changed = played[:2] + [(*game[:4], 0, 45) for game in played[2:]]
    unplayed = played[:2] + [(*game[:4], None, None) for game in played[2:]]

    before = built_stats(tmp_path / "played", played, week=2)

    assert list(before) == ["g2", "g3"]
    assert built_stats(tmp_path / "changed", changed, week=2, boost="g2") == before
    assert built_stats(tmp_path / "unplayed", unplayed, week=2) == before
    # the change must show up a week later, or this test would prove nothing
    later = built_stats(tmp_path / "later", played, week=3)
    assert built_stats(tmp_path / "later-changed", changed, week=3, boost="g2") != later
