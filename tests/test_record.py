"""Tests for ml.record and the Vegas parts of ml.predict and ml.data. No network."""

import socket

import pandas as pd
import pytest

from ml import data, predict, record


def game(game_id, week, pick, home_probability, spread, score=(None, None)):
    """One made-up game. `pick` is "H" or "A"; `score` is (home, away)."""
    return {
        "game_id": game_id,
        "week": week,
        "home_team": f"{game_id}H",
        "away_team": f"{game_id}A",
        "pick": f"{game_id}{pick}",
        "home_win_probability": home_probability,
        "spread_line": spread,
        "home_score": score[0],
        "away_score": score[1],
    }


HOME_WON, AWAY_WON, TIE = (20, 10), (10, 20), (17, 17)

# comments say which of the model and Vegas was right
GAMES = [
    game("a", 1, "H", 0.90, 3, HOME_WON),  # agree, both
    game("d", 1, "H", 0.55, -1, TIE),  # disagree, tie
    game("b", 1, "A", 0.30, 3, AWAY_WON),  # disagree, model
    game("c", 1, "H", 0.60, -2, AWAY_WON),  # disagree, Vegas
    game("e", 1, "H", 0.80, -7, HOME_WON),  # disagree, model
    game("f", 2, "H", 0.75, 4, AWAY_WON),  # agree, neither
    game("g", 2, "H", 0.52, -2.5, AWAY_WON),  # disagree, Vegas
    game("h", 2, "H", 0.51, 0, HOME_WON),  # no favorite
    game("i", 2, "A", 0.10, 6),  # disagree, not played
    game("j", 2, "A", 0.35, 1, HOME_WON),  # disagree, Vegas
]


def tables(games):
    """Split made-up games into the saved picks and the downloaded games file."""
    table = pd.DataFrame(games)
    scores = ["home_score", "away_score"]
    return table.drop(columns=scores), table[["game_id", *scores]]


def scored(games=GAMES):
    return record.score(*tables(games))


@pytest.mark.parametrize(
    "spread, favorite", [(3, "KC"), (-3, "DAL"), (0.5, "KC"), (0, None), (None, None)]
)
def test_vegas_pick_follows_the_sign_of_the_spread(spread, favorite):
    games = pd.DataFrame({"home_team": ["KC"], "away_team": ["DAL"], "spread_line": [spread]})

    pick = record.vegas_pick(games).iloc[0]

    assert pd.isna(pick) if favorite is None else pick == favorite


def test_a_disagreement_is_a_favorite_other_than_the_models_pick():
    table = scored()

    assert list(table[table.disagree].game_id) == ["d", "b", "c", "e", "g", "i", "j"]


def test_ties_and_unplayed_games_have_no_winner():
    table = scored().set_index("game_id")

    assert table.winner[["d", "i"]].isna().all()
    assert table.played["d"] and not table.played["i"]
    assert (table.winner["a"], table.winner["b"]) == ("aH", "bA")


def test_a_pick_missing_from_the_games_file_counts_as_not_played():
    picks, games = tables([game("a", 1, "H", 0.6, 3, HOME_WON)])

    table = record.score(picks, games[games.game_id != "a"])

    assert not table.played[0]
    assert pd.isna(table.winner[0])


def test_the_saved_spread_is_used_not_the_current_one():
    picks, games = tables([game("a", 1, "H", 0.6, 3, HOME_WON)])

    table = record.score(picks, games.assign(spread_line=-10))

    assert table.vegas[0] == "aH"


def test_weekly_and_season_counts():
    lines = record.report(scored(), 2025).splitlines()

    # picks, model right, Vegas right, Brier, disagreements, model there, Vegas there
    assert "| 1 | 5 | 3 of 4 | 2 of 4 | 0.125 | 4 | 2 of 3 | 1 of 3 |" in lines
    assert "| 2 | 5 | 0 of 3 | 2 of 3 | 0.374 | 3 | 0 of 2 | 2 of 2 |" in lines
    assert "| **Season** | 10 | 3 of 7 | 4 of 7 | 0.249 | 7 | 2 of 5 | 3 of 5 |" in lines


def test_brier_is_the_mean_squared_error_of_the_home_win_probability():
    games = [
        game("a", 1, "H", 0.9, 3, HOME_WON),  # (0.9 - 1)^2 = 0.01
        game("b", 1, "A", 0.3, 3, AWAY_WON),  # (0.3 - 0)^2 = 0.09
        game("c", 1, "H", 0.8, 3, AWAY_WON),  # (0.8 - 0)^2 = 0.64
    ]

    assert record.brier(scored(games)) == pytest.approx(0.74 / 3)


def test_brier_counts_a_finished_game_with_no_favorite():
    games = [game("a", 1, "H", 0.6, 0, HOME_WON), game("b", 1, "H", 0.8, None, HOME_WON)]

    assert record.brier(scored(games)) == pytest.approx((0.16 + 0.04) / 2)


def test_brier_leaves_out_ties_and_unplayed_games():
    games = [
        game("a", 1, "H", 0.6, 3, HOME_WON),
        game("b", 1, "H", 0.9, 3, TIE),
        game("c", 1, "H", 0.9, 3),
    ]

    assert record.brier(scored(games)) == pytest.approx(0.16)


@pytest.mark.parametrize("score", [TIE, (None, None)])
def test_there_is_no_brier_score_without_a_winner(score):
    assert record.brier(scored([game("a", 1, "H", 0.6, 3, score)])) is None


def test_totals_with_nothing_finished_are_plain_zeros():
    counts = record.totals(scored([game("a", 1, "H", 0.6, -3)]))

    assert (counts.pop("picks"), counts.pop("disagreements")) == (1, 1)
    assert counts.pop("model_brier") is None
    assert set(counts.values()) == {0}
    assert all(type(value) is int for value in counts.values())


def test_disagreements_are_listed_by_week_then_most_confident_first():
    text = record.report(scored(), 2025)

    rows = text.split("## Disagreements")[1].strip().splitlines()[2:]

    assert rows == [
        "| 1 | eA at eH | eH | 80% | eA | 7 | model |",
        "| 1 | bA at bH | bA | 70% | bH | 3 | model |",
        "| 1 | cA at cH | cH | 60% | cA | 2 | Vegas |",
        "| 1 | dA at dH | dH | 55% | dA | 1 | tie |",
        "| 2 | iA at iH | iA | 90% | iH | 6 | not played yet |",
        "| 2 | jA at jH | jA | 65% | jH | 1 | Vegas |",
        "| 2 | gA at gH | gH | 52% | gA | 2.5 | Vegas |",
    ]


def test_report_with_nothing_to_judge_or_disagree_on():
    text = record.report(scored([game("a", 1, "H", 0.6, 3)]), 2025)

    assert "| 1 | 1 | - | - | - | 0 | - | - |" in text
    assert "None so far." in text


def test_playoff_weeks_are_named_as_rounds_and_stay_in_week_order():
    # every game is a disagreement, so each week is a row in both tables
    weeks = [22, 20, 18, 21, 19]
    games = [game(f"w{week}", week, "A", 0.4, 3) for week in weeks]

    text = record.report(scored(games), 2025)

    weekly, disagreements = text.split("## Disagreements")
    names = ["18", "Wild Card", "Divisional Round", "Conference Championship", "Super Bowl"]
    for table, extra_rows in ((weekly, ["**Season**"]), (disagreements, [])):
        rows = [line for line in table.splitlines() if line.startswith("| ")]
        assert [row.split("|")[1].strip() for row in rows[1:]] == names + extra_rows


def save(tmp_path, season, games):
    """Write a season's picks file and the games file, as main() expects them."""
    picks, scores = tables(games)
    (tmp_path / "picks").mkdir(exist_ok=True)
    (tmp_path / "data").mkdir(exist_ok=True)
    picks.to_csv(tmp_path / "picks" / f"{season}.csv", index=False)
    scores.to_csv(tmp_path / "data" / "games.csv", index=False)


def run(tmp_path, **options):
    record.main(data_dir=tmp_path / "data", picks_dir=tmp_path / "picks", **options)


@pytest.fixture(autouse=True)
def no_download(monkeypatch):
    def fail(*args):
        raise AssertionError("tried to download")

    monkeypatch.setattr(data, "download", fail)


def test_main_writes_the_latest_seasons_record(tmp_path, capsys):
    save(tmp_path, 2024, [game("old", 1, "H", 0.6, 3, HOME_WON)])
    save(tmp_path, 2025, GAMES)
    picks = sorted((tmp_path / "picks").glob("*.csv"))
    before = [file.read_bytes() for file in picks]

    run(tmp_path, download=False)

    assert [file.read_bytes() for file in picks] == before  # the record never edits picks
    path = tmp_path / "picks" / "2025-record.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# 2025 record against Vegas")
    assert "| **Season** | 10 | 3 of 7 | 4 of 7 |" in text
    assert "old" not in text
    assert not (tmp_path / "picks" / "2024-record.md").exists()
    assert f"saved to {path}" in capsys.readouterr().out


def test_main_can_be_run_again_over_its_own_record(tmp_path):
    save(tmp_path, 2025, GAMES)
    run(tmp_path, download=False)

    run(tmp_path, download=False)

    assert (tmp_path / "picks" / "2025-record.md").exists()


def test_main_downloads_the_games_file_by_default(tmp_path, monkeypatch):
    save(tmp_path, 2025, [game("a", 1, "H", 0.6, 3)])
    fresh = tmp_path / "fresh.csv"
    tables([game("a", 1, "H", 0.6, 3, HOME_WON)])[1].to_csv(fresh, index=False)
    monkeypatch.setattr(data, "download_games", lambda folder: fresh)

    run(tmp_path)

    text = (tmp_path / "picks" / "2025-record.md").read_text(encoding="utf-8")
    assert "| 1 | 1 | 1 of 1 | 1 of 1 |" in text


def test_main_with_no_saved_picks_says_so_and_writes_nothing(tmp_path, capsys):
    run(tmp_path)

    assert "no saved picks yet" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


def test_show_marks_only_disagreements(capsys):
    picks, _ = tables(
        [
            game("a", 1, "H", 0.6, 3),
            game("b", 1, "H", 0.6, -3),
            game("c", 1, "H", 0.6, 0),
            game("d", 1, "H", 0.6, None),
        ]
    )

    predict.show(picks.assign(kickoff="2025-09-07T13:00:00-04:00", qb_uncertain=False))

    lines = capsys.readouterr().out.splitlines()
    assert [line for line in lines if "Vegas favors" in line] == [lines[1]]
    assert lines[1].endswith("<< Vegas favors bA")


def test_show_keeps_the_quarterback_note_on_a_disagreement(capsys):
    picks, _ = tables([game("a", 1, "H", 0.6, -3)])

    predict.show(picks.assign(kickoff="2025-09-07T13:00:00-04:00", qb_uncertain=True))

    assert "<< Vegas favors aA  (quarterback is a guess)" in capsys.readouterr().out


def test_downloading_the_games_file_has_a_time_limit(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(data, "download", lambda url, path: seen.append(socket.getdefaulttimeout()))
    previous = socket.getdefaulttimeout()

    try:
        socket.setdefaulttimeout(None)
        path = data.download_games(tmp_path / "data")
    finally:
        socket.setdefaulttimeout(previous)

    assert seen == [data.TIMEOUT]
    assert path == tmp_path / "data" / "games.csv"
