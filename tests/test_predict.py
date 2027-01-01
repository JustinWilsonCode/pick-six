"""Tests for ml.predict, using a few made-up games."""

import json
from datetime import UTC, datetime, timedelta

import joblib
import numpy as np
import pandas as pd
import pytest
from test_features import SCHEDULE, write_data

from ml import predict
from ml.features import EXTENDED

# A finished 2024 season to train on, one finished 2025 week, then two games to pick
GAMES = SCHEDULE[:6] + [
    (2025, "2025-09-07", "PHI", "KC", 28, 3),
    (2025, "2025-09-07", "DAL", "BUF", 14, 35),
    (2025, "2025-09-14", "KC", "DAL", None, None),  # g8, Sunday 1 pm
    (2025, "2025-09-15", "BUF", "PHI", None, None),  # g9, Monday night
]


def eastern(day, hour, minute=0):
    return datetime(2025, 9, day, hour, minute, tzinfo=predict.EASTERN)


@pytest.fixture
def folders(tmp_path, monkeypatch):
    """Folders for main(), with made-up data and downloading blocked."""

    def no_download(*args):
        raise AssertionError("tried to download")

    monkeypatch.setattr(predict.data, "main", no_download)
    (tmp_path / "data").mkdir()
    write_data(
        tmp_path / "data",
        GAMES,
        week=[1, 1, 2, 2, 3, 3, 1, 1, 2, 2],
        gametime=["13:00"] * 9 + ["20:15"],
        spread_line=3.5,
    )
    return {f"{name}_dir": tmp_path / name for name in ["data", "models", "picks"]}


def run(folders, now):
    predict.main(**folders, now=now, download=False)


def saved_rows(folders):
    """The picks file as text lines, keyed by game_id."""
    lines = (folders["picks_dir"] / "2025.csv").read_text().splitlines()
    column = lines[0].split(",").index("game_id")
    rows = {line.split(",")[column]: line for line in lines[1:]}
    assert len(rows) == len(lines) - 1, "a game is listed twice"
    return rows


def schedule(*rows):
    columns = ["season", "week", "gameday", "gametime", "home_score"]
    return pd.DataFrame(rows, columns=columns)


@pytest.mark.parametrize(
    "now, expected",
    [
        (eastern(7, 12), (2025, 1)),
        (eastern(7, 13), (2025, 2)),  # at kickoff a game has started, score or not
        (eastern(14, 13), None),
    ],
)
def test_next_week_is_the_earliest_game_not_yet_kicked_off(now, expected):
    games = schedule(
        (2025, 2, "2025-09-14", "13:00", None),  # listed out of order on purpose
        (2025, 1, "2025-09-07", "13:00", None),
    )

    assert predict.next_week(games, now) == expected


def test_next_week_skips_games_that_already_have_a_score():
    games = schedule(
        (2025, 1, "2025-09-07", "13:00", 21),
        (2025, 2, "2025-09-14", "13:00", None),
    )

    assert predict.next_week(games, eastern(1, 12)) == (2025, 2)


def test_missing_stats_names_finished_games_without_play_by_play(tmp_path):
    games = pd.DataFrame(
        {
            "game_id": ["old", "complete", "no_qb", "no_team", "unplayed"],
            "season": [2024, 2025, 2025, 2025, 2025],
            "home_score": [7, 7, 7, 7, None],
        }
    )
    for name, ids in [
        ("team_game_stats.csv", ["complete", "no_qb"]),
        ("qb_game_stats.csv", ["complete", "no_team"]),
    ]:
        pd.DataFrame({"game_id": ids}).to_csv(tmp_path / name, index=False)

    assert predict.missing_stats(games, tmp_path, 2025) == ["no_qb", "no_team"]


def test_missing_stats_is_sorted_without_duplicates(tmp_path):
    games = pd.DataFrame({"game_id": ["c", "a", "b", "a"], "season": 2025, "home_score": 7})
    for name in ["team_game_stats.csv", "qb_game_stats.csv"]:
        pd.DataFrame({"game_id": ["none"]}).to_csv(tmp_path / name, index=False)

    assert predict.missing_stats(games, tmp_path, 2025) == ["a", "b", "c"]


def picks_table(kickoffs, pick):
    """A minimal picks table: {game_id: kickoff}."""
    return pd.DataFrame(
        {"game_id": list(kickoffs), "kickoff": list(kickoffs.values()), "pick": pick}
    )


def test_a_game_past_its_saved_kickoff_stays_locked_if_moved_later(tmp_path):
    path = tmp_path / "picks" / "2025.csv"
    first = {"a": "2025-09-14T13:00:00-04:00", "b": "2025-09-15T20:15:00-04:00"}
    predict.save_picks(picks_table(first, "KC"), path, eastern(10, 9))
    moved = {**first, "a": "2025-09-16T13:00:00-04:00"}

    saved = predict.save_picks(picks_table(moved, "DAL"), path, eastern(14, 14))

    assert list(saved.game_id) == ["b"]  # only what was actually saved
    rows = pd.read_csv(path).set_index("game_id")
    assert (rows.pick["a"], rows.kickoff["a"]) == ("KC", first["a"])
    assert rows.pick["b"] == "DAL"


def test_a_failed_write_leaves_the_old_picks_file_unchanged(tmp_path, monkeypatch):
    path = tmp_path / "2025.csv"
    kickoffs = {"a": "2025-09-14T13:00:00-04:00"}
    predict.save_picks(picks_table(kickoffs, "KC"), path, eastern(10, 9))
    before = path.read_bytes()

    def broken_write(table, target, **options):
        target.write_text("half a fi")
        raise OSError("disk full")

    monkeypatch.setattr(pd.DataFrame, "to_csv", broken_write)

    with pytest.raises(OSError, match="disk full"):
        predict.save_picks(picks_table(kickoffs, "DAL"), path, eastern(10, 10))

    assert path.read_bytes() == before


def test_season_model_trains_on_earlier_seasons_once_then_reuses_it(tmp_path, monkeypatch):
    dataset = pd.DataFrame({"season": [2023, 2024, 2025, 2026], "home_win": [1, 0, None, None]})
    trained_on = []

    def fake_train(games):
        trained_on.append(list(games.season))
        return "the model"

    monkeypatch.setattr(predict, "train", fake_train)

    first = predict.season_model(dataset, 2025, tmp_path / "models")
    second = predict.season_model(dataset, 2025, tmp_path / "models")

    assert trained_on == [[2023, 2024]]
    assert first == second == "the model"
    assert joblib.load(tmp_path / "models" / "season_2025.joblib") == "the model"


class FixedModel:
    """Gives each game a chosen home-win probability."""

    def __init__(self, probabilities):
        self.probabilities = np.array(probabilities)

    def predict_proba(self, features):
        return np.column_stack([1 - self.probabilities, self.probabilities])


def test_make_picks_chooses_the_team_more_likely_to_win(monkeypatch):
    # FixedModel has no weights to explain; test_factors.py covers the real thing
    monkeypatch.setattr(predict, "pick_factors", lambda model, games: [[]] * len(games))
    games = pd.DataFrame(0.0, index=range(2), columns=EXTENDED).assign(
        season=2025,
        week=2,
        game_id=["a", "b"],
        gameday="2025-09-14",
        gametime="13:00",
        home_team=["KC", "BUF"],
        away_team=["DAL", "PHI"],
        home_qb_id="h",
        away_qb_id="a",
        qb_uncertain=False,
        spread_line=3.5,
    )

    picks = predict.make_picks(FixedModel([0.8, 0.3]), games, eastern(10, 9))

    assert list(picks.pick) == ["KC", "PHI"]
    assert list(picks.home_win_probability) == [0.8, 0.3]  # the home team's, either way
    assert picks.kickoff[0] == "2025-09-14T13:00:00-04:00"


def test_saved_factors_are_json_that_matches_the_saved_probability(folders):
    run(folders, eastern(10, 9))

    picks = pd.read_csv(folders["picks_dir"] / "2025.csv")
    for pick in picks.itertuples():
        factors = json.loads(pick.factors)
        assert factors
        total = sum(f["push"] if f["favors"] == pick.home_team else -f["push"] for f in factors)
        assert 1 / (1 + np.exp(-total)) == pytest.approx(pick.home_win_probability, abs=0.002)


def test_each_pick_is_saved_with_both_teams_numbers_before_the_game(folders):
    run(folders, eastern(10, 9))

    picks = pd.read_csv(folders["picks_dir"] / "2025.csv").set_index("game_id")
    records = {
        game_id: (sides["home"]["record"], sides["away"]["record"])
        for game_id, sides in picks.stats.map(json.loads).items()
    }
    assert records == {"g8": ("0-1", "0-1"), "g9": ("1-0", "1-0")}  # week 1 only


def test_a_started_game_from_a_file_without_factors_is_not_filled_in(folders):
    path = folders["picks_dir"] / "2025.csv"
    run(folders, eastern(10, 9))
    pd.read_csv(path).drop(columns="factors").to_csv(path, index=False)  # an older file
    before = pd.read_csv(path, dtype=str).set_index("game_id")

    run(folders, eastern(14, 13))  # g8 is just kicking off

    after = pd.read_csv(path, dtype=str).set_index("game_id")
    pd.testing.assert_series_equal(after.loc["g8", before.columns], before.loc["g8"])
    assert pd.isna(after.factors["g8"])
    assert json.loads(after.factors["g9"])


def test_a_game_already_kicked_off_is_not_added_to_the_picks(folders):
    run(folders, eastern(14, 14))  # g8 has started and has no score yet

    assert list(saved_rows(folders)) == ["g9"]


def test_rerunning_replaces_unstarted_games_and_leaves_started_ones_alone(folders):
    run(folders, eastern(10, 9))
    before = saved_rows(folders)

    run(folders, eastern(14, 13))  # g8 is just kicking off
    after = saved_rows(folders)

    assert after["g8"] == before["g8"]
    assert after["g9"] != before["g9"]
    assert "2025-09-14T13:00:00" in after["g9"]  # made_at of the second run


def test_main_saves_and_prints_picks_for_the_next_week(folders, capsys):
    run(folders, eastern(10, 9))

    picks = pd.read_csv(folders["picks_dir"] / "2025.csv")
    assert list(picks.game_id) == ["g8", "g9"]
    assert list(picks.week) == [2, 2]
    assert picks.pick[0] in ("KC", "DAL")
    assert picks.pick[1] in ("PHI", "BUF")
    assert picks.home_win_probability.between(0, 1).all()
    assert (folders["models_dir"] / "season_2025.joblib").exists()
    output = capsys.readouterr().out
    assert "2025 week 2: 2 games" in output
    assert "DAL at KC" in output
    assert "WARNING" not in output


def edit_games(folders, game_id, **changes):
    """Change one game's row in games.csv."""
    path = folders["data_dir"] / "games.csv"
    games = pd.read_csv(path)
    for column, value in changes.items():
        games.loc[games.game_id == game_id, column] = value
    games.to_csv(path, index=False)


def test_main_keeps_a_started_game_locked_when_it_is_moved_later(folders, capsys):
    run(folders, eastern(10, 9))
    before = saved_rows(folders)
    edit_games(folders, "g8", gameday="2025-09-16")
    capsys.readouterr()

    run(folders, eastern(14, 14))

    assert saved_rows(folders)["g8"] == before["g8"]
    output = capsys.readouterr().out
    assert "2025 week 2: 1 games" in output
    assert "DAL at KC" not in output


@pytest.mark.parametrize("minute, final", [(59, False), (60, True), (61, True)])
def test_a_saved_pick_is_final_two_hours_before_its_eastern_kickoff(folders, minute, final):
    run(folders, eastern(10, 9))
    before = saved_rows(folders)
    # g8 kicks off at 13:00 Eastern (17:00 UTC), so two hours before is 15:00 UTC
    now = datetime(2025, 9, 14, 14, tzinfo=UTC) + timedelta(minutes=minute)

    run(folders, now)

    after = saved_rows(folders)
    assert (after["g8"] == before["g8"]) is final
    assert after["g9"] != before["g9"]  # the later game is still updated


def test_a_game_within_two_hours_of_kickoff_is_not_added_to_the_picks(folders):
    run(folders, eastern(14, 12))

    assert list(saved_rows(folders)) == ["g9"]


def test_nothing_is_changed_when_every_game_left_is_about_to_start(folders, capsys):
    run(folders, eastern(10, 9))
    path = folders["picks_dir"] / "2025.csv"
    before = path.read_bytes()
    capsys.readouterr()

    run(folders, eastern(15, 19))  # g9 kicks off at 20:15

    assert path.read_bytes() == before
    assert "started or is about to. No picks were changed." in capsys.readouterr().out


def test_a_later_weeks_run_keeps_the_earlier_weeks_rows(folders):
    run(folders, eastern(10, 9))
    before = saved_rows(folders)
    played = [(*game[:4], 21, 14) for game in GAMES[8:]]
    week_3 = (2025, "2025-09-21", "KC", "BUF", None, None)  # g10
    write_data(
        folders["data_dir"],
        GAMES[:8] + played + [week_3],
        week=[1, 1, 2, 2, 3, 3, 1, 1, 2, 2, 3],
        gametime=["13:00"] * 9 + ["20:15", "13:00"],
        spread_line=3.5,
    )

    run(folders, eastern(17, 9))

    after = saved_rows(folders)
    assert list(after) == ["g8", "g9", "g10"]
    assert {game: after[game] for game in before} == before


def test_main_warns_about_missing_play_by_play_and_still_saves(folders, capsys):
    path = folders["data_dir"] / "team_game_stats.csv"
    stats = pd.read_csv(path)
    stats[stats.game_id != "g7"].to_csv(path, index=False)

    run(folders, eastern(10, 9))

    assert "WARNING: no play-by-play yet for g7." in capsys.readouterr().out
    assert list(saved_rows(folders)) == ["g8", "g9"]


def test_an_unlisted_quarterback_is_marked_as_a_guess(folders, capsys):
    edit_games(folders, "g8", away_qb_id=None)

    run(folders, eastern(10, 9))

    picks = pd.read_csv(folders["picks_dir"] / "2025.csv").set_index("game_id")
    assert picks.qb_uncertain.to_dict() == {"g8": True, "g9": False}
    lines = capsys.readouterr().out.splitlines()
    noted = [line for line in lines if "(quarterback is a guess)" in line]
    assert len(noted) == 1 and "DAL at KC" in noted[0]


def test_main_waits_while_an_earlier_game_has_no_score(tmp_path, capsys):
    games = pd.DataFrame(
        {
            "game_id": ["monday", "next"],
            "season": [2025, 2025],
            "week": [2, 3],
            "gameday": ["2025-09-15", "2025-09-21"],
            "gametime": ["20:15", "13:00"],
            "home_score": [None, None],
        }
    )
    games.to_csv(tmp_path / "games.csv", index=False)
    during_the_game = pd.Timestamp("2025-09-15 21:00", tz="America/New_York")

    predict.main(
        data_dir=tmp_path, picks_dir=tmp_path / "picks", now=during_the_game, download=False
    )

    assert "waiting on final scores for monday" in capsys.readouterr().out
    assert not (tmp_path / "picks").exists()


def test_main_reads_the_clock_again_before_saving(folders, monkeypatch, capsys):
    # first reading: nothing has started. second: every game has kicked off meanwhile
    readings = iter([eastern(1, 0), eastern(30, 23)])

    class SlowClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(readings)

    monkeypatch.setattr(predict, "datetime", SlowClock)

    run(folders, None)

    assert "every game this week has started" in capsys.readouterr().out
    assert not folders["picks_dir"].exists()


# how long before g8, the next game, main() is run
LIMIT = timedelta(days=predict.MOST_DAYS_AHEAD)


def test_main_makes_no_picks_file_when_the_next_game_is_far_off(folders, capsys):
    run(folders, eastern(14, 13) - timedelta(days=60))

    output = capsys.readouterr().out
    assert "the next game is on September 14, 2025. It is too early to pick it." in output
    assert not folders["picks_dir"].exists()


@pytest.mark.parametrize(
    "ahead, picked",
    [
        (LIMIT - timedelta(days=1), True),
        (LIMIT, True),  # g9 is further off than this, but only the first game counts
        (LIMIT + timedelta(minutes=1), False),
    ],
)
def test_main_picks_only_when_the_next_game_is_within_the_limit(folders, ahead, picked):
    run(folders, eastern(14, 13) - ahead)

    path = folders["picks_dir"] / "2025.csv"
    assert path.exists() is picked
    if picked:
        assert list(saved_rows(folders)) == ["g8", "g9"]
