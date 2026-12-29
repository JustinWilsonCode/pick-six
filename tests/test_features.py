"""Tests for ml.features, using a few made-up games."""

import pandas as pd
import pytest

from ml.features import (
    ELO_HFA,
    EXTENDED,
    build_dataset,
    elo_ratings,
    fill_expected_qbs,
    load_games,
    qb_ratings,
    team_features,
)

# (season, date, home, away, home score, away score)
SCHEDULE = [
    (2024, "2024-09-08", "KC", "BUF", 24, 17),
    (2024, "2024-09-08", "PHI", "DAL", 10, 20),
    (2024, "2024-09-15", "BUF", "PHI", 31, 14),
    (2024, "2024-09-15", "DAL", "KC", 13, 27),
    (2024, "2024-09-22", "KC", "PHI", 21, 20),
    (2024, "2024-09-22", "BUF", "DAL", 17, 16),
    (2025, "2025-09-07", "PHI", "KC", 28, 3),
    (2025, "2025-09-07", "DAL", "BUF", 14, 35),
]


def make_games(schedule):
    rows = []
    for i, (season, day, home, away, home_score, away_score) in enumerate(schedule):
        rows.append(
            {
                "game_id": f"g{i}",
                "season": season,
                "gameday": day,
                "home_team": home,
                "away_team": away,
                "home_score": home_score,
                "away_score": away_score,
                "home_qb_id": f"qb_{home}",
                "away_qb_id": f"qb_{away}",
                "location": "Home",
                "home_rest": 7,
                "away_rest": 7,
            }
        )
    return pd.DataFrame(rows)


def write_data(folder, schedule, boost=None, **columns):
    """Write the three CSV files. As in real data, unplayed games have no stats.

    `boost` inflates the home team's play-by-play stats in one game.
    `columns` overrides columns of games.csv.
    """
    games = make_games(schedule).assign(**columns)
    team_rows, qb_rows = [], []
    for i, game in games.iterrows():
        if pd.isna(game.home_score):
            continue
        for side in ["home", "away"]:
            extra = 1.0 if game.game_id == boost and side == "home" else 0.0
            team = game[f"{side}_team"]
            value = 0.01 * i + (0.05 if side == "home" else 0.0) + extra
            team_rows.append(
                {
                    "game_id": game.game_id,
                    "team": team,
                    "plays": 60,
                    "epa": value,
                    "success": value,
                    "pass_epa": value,
                    "rush_epa": value,
                    "turnovers": 1 + extra,
                }
            )
            qb_rows.append(
                {
                    "game_id": game.game_id,
                    "qb_id": f"qb_{team}",
                    "dropbacks": 30,
                    "qb_epa_sum": value * 30,
                }
            )
    games.to_csv(folder / "games.csv", index=False)
    pd.DataFrame(team_rows).to_csv(folder / "team_game_stats.csv", index=False)
    pd.DataFrame(qb_rows).to_csv(folder / "qb_game_stats.csv", index=False)


def features(folder, schedule, boost=None):
    folder.mkdir()
    write_data(folder, schedule, boost)
    return build_dataset(folder).set_index("game_id")[EXTENDED]


def test_a_game_never_uses_its_own_result_or_later_ones(tmp_path):
    changed = list(SCHEDULE)
    changed[4] = (2024, "2024-09-22", "KC", "PHI", 0, 45)  # flip and inflate game g4

    before = features(tmp_path / "before", SCHEDULE)
    after = features(tmp_path / "after", changed, boost="g4")

    up_to_changed = ["g2", "g3", "g4", "g5"]  # g5 is played the same day as g4
    pd.testing.assert_frame_equal(before.loc[up_to_changed], after.loc[up_to_changed])
    # the change must show up later, or this test would prove nothing
    assert not before.loc[["g6", "g7"]].equals(after.loc[["g6", "g7"]])


def test_elo_rises_for_the_winner_and_falls_for_the_loser(tmp_path):
    rematch = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-15", "KC", "BUF", 20, 10),
    ]
    write_data(tmp_path, rematch)

    first, second = elo_ratings(load_games(tmp_path))

    assert second > first


def test_relocated_teams_use_their_current_code(tmp_path):
    write_data(tmp_path, [(2015, "2015-09-13", "OAK", "SD", 13, 33)])

    game = load_games(tmp_path).iloc[0]

    assert (game.home_team, game.away_team) == ("LV", "LAC")


def test_unplayed_games_are_dropped_unless_their_week_is_asked_for(tmp_path):
    schedule = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-15", "KC", "BUF", None, None),
        (2024, "2024-09-22", "KC", "BUF", None, None),
    ]
    write_data(tmp_path, schedule, week=[1, 2, 3])

    assert list(load_games(tmp_path).game_id) == ["g0"]
    games = load_games(tmp_path, upcoming=(2024, 2))
    assert list(games.game_id) == ["g0", "g1"]
    assert pd.isna(games.home_win[1])


def test_asking_for_a_week_with_no_games_is_an_error(tmp_path):
    write_data(tmp_path, SCHEDULE[:2], week=[1, 1])

    with pytest.raises(ValueError, match="no games in 2024 week 2"):
        load_games(tmp_path, upcoming=(2024, 2))


def test_asking_for_a_week_after_unfinished_games_is_an_error(tmp_path):
    schedule = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-15", "KC", "BUF", None, None),
        (2024, "2024-09-22", "KC", "BUF", None, None),
    ]
    write_data(tmp_path, schedule, week=[1, 2, 3])

    with pytest.raises(ValueError, match="earlier games are unfinished"):
        load_games(tmp_path, upcoming=(2024, 3))


def test_features_are_the_same_before_and_after_a_game_is_played(tmp_path):
    week = [1, 1, 2, 2, 3, 3]
    played = SCHEDULE[:6]  # the 2024 games
    unplayed = list(played)
    for i in [4, 5]:  # week 3 of 2024 has not been played yet
        unplayed[i] = (*played[i][:4], None, None)
    (tmp_path / "before").mkdir()
    (tmp_path / "after").mkdir()
    write_data(tmp_path / "before", unplayed, week=week)
    write_data(tmp_path / "after", played, week=week)

    before = build_dataset(tmp_path / "before", upcoming=(2024, 3)).set_index("game_id")
    after = build_dataset(tmp_path / "after").set_index("game_id")

    pd.testing.assert_frame_equal(
        before.loc[["g4", "g5"], EXTENDED], after.loc[["g4", "g5"], EXTENDED]
    )


def test_a_blank_quarterback_is_filled_with_the_teams_latest_starter(tmp_path):
    schedule = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-15", "KC", "BUF", 20, 10),
        (2024, "2024-09-22", "KC", "BUF", None, None),
    ]
    write_data(
        tmp_path,
        schedule,
        week=[1, 2, 3],
        home_qb_id=["old", "new", None],  # KC changed starters in week 2
        away_qb_id=["other", "other", "backup"],
    )

    game = build_dataset(tmp_path, upcoming=(2024, 3)).set_index("game_id").loc["g2"]

    assert (game.home_qb_id, game.away_qb_id) == ("new", "backup")
    assert game.qb_uncertain
    assert game.diff_qb_change == 0 - 1  # only BUF changes from its previous game


def test_a_blank_quarterback_in_a_finished_game_keeps_the_last_known_starter(tmp_path):
    schedule = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-15", "KC", "BUF", 20, 10),
        (2024, "2024-09-22", "KC", "BUF", None, None),
    ]
    write_data(
        tmp_path,
        schedule,
        week=[1, 2, 3],
        home_qb_id=["starter", None, None],
        away_qb_id=["other", "other", "other"],
    )

    games = fill_expected_qbs(load_games(tmp_path, upcoming=(2024, 3)))

    assert games.set_index("game_id").home_qb_id["g2"] == "starter"


def test_elo_moves_one_third_back_toward_1500_in_a_new_season(tmp_path):
    def kc_rating_against_a_new_team(season):
        schedule = [
            (2024, "2024-09-08", "KC", "BUF", 24, 17),
            (season, f"{season}-09-15", "KC", "DAL", 20, 10),
        ]
        write_data(tmp_path, schedule, location="Neutral")
        return elo_ratings(load_games(tmp_path))[1]  # DAL is at 1500, so this is KC - 1500

    same_season = kc_rating_against_a_new_team(2024)
    next_season = kc_rating_against_a_new_team(2025)

    assert same_season > 0
    assert next_season == pytest.approx(same_season * 2 / 3)


@pytest.mark.parametrize("location, advantage", [("Home", ELO_HFA), ("Neutral", 0)])
def test_neutral_sites_get_no_home_advantage(tmp_path, location, advantage):
    write_data(tmp_path, SCHEDULE[:1], location=location)

    assert elo_ratings(load_games(tmp_path)) == [advantage]


def test_qb_change_compares_with_the_teams_previous_game(tmp_path):
    schedule = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-15", "BUF", "KC", 13, 27),
        (2024, "2024-09-22", "KC", "BUF", 21, 20),
        (2024, "2024-09-29", "BUF", "KC", 17, 16),
    ]
    # KC starts a, b, b, a; BUF always starts c
    write_data(tmp_path, schedule, home_qb_id=["a", "c", "b", "c"], away_qb_id=["c", "b", "c", "a"])

    rows = team_features(load_games(tmp_path), tmp_path)

    assert list(rows[rows.team == "KC"].qb_change) == [0, 1, 0, 1]
    assert list(rows[rows.team == "BUF"].qb_change) == [0, 0, 0, 0]


def test_diff_features_are_home_minus_away(tmp_path):
    schedule = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-08", "PHI", "DAL", 10, 20),
        (2024, "2024-09-15", "KC", "PHI", 21, 20),
    ]
    write_data(tmp_path, schedule, home_rest=10, location="Neutral")

    game = build_dataset(tmp_path).set_index("game_id").loc["g2"]

    assert game.diff_pf_roll == 24 - 10
    assert game.diff_pa_roll == 17 - 20
    assert game.diff_win_pct_roll == 1 - 0
    assert game.diff_off_epa == pytest.approx(0.05 - 0.06)  # made-up stats from write_data
    assert game.diff_def_epa == pytest.approx(0.00 - 0.01)
    # each quarterback has 30 earlier dropbacks, blended with the 150-play prior
    assert game.diff_qb_rating == pytest.approx((0.05 - 0.06) * 30 / 180)
    assert game.rest_diff == 10 - 7
    assert game.is_neutral == 1


def test_first_game_of_a_season_uses_last_seasons_win_share(tmp_path):
    schedule = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-15", "KC", "BUF", 20, 10),
        (2024, "2024-09-22", "KC", "BUF", 3, 30),
        (2025, "2025-09-07", "KC", "BUF", 0, 14),
        (2025, "2025-09-14", "KC", "BUF", 27, 7),
    ]
    write_data(tmp_path, schedule)

    games = build_dataset(tmp_path).set_index("game_id")

    assert games.home_win_pct_season["g3"] == pytest.approx(2 / 3)
    assert games.away_win_pct_season["g3"] == pytest.approx(1 / 3)
    assert games.home_win_pct_season["g4"] == 0  # only this season's loss counts now


def test_elo_ratings_can_also_collect_each_teams_rating_before_the_game(tmp_path):
    rematch = [
        (2024, "2024-09-08", "KC", "BUF", 24, 17),
        (2024, "2024-09-15", "KC", "BUF", 20, 10),
    ]
    write_data(tmp_path, rematch)
    before = []

    gaps = elo_ratings(load_games(tmp_path), before)

    assert before[0] == (1500, 1500)  # nothing from the first game's own result
    home, away = before[1]
    assert home > 1500 > away
    assert gaps[1] == pytest.approx(home - away + ELO_HFA)


def test_quarterback_ratings_are_given_for_each_side_as_well_as_the_gap(tmp_path):
    write_data(tmp_path, SCHEDULE[:6])

    ratings = qb_ratings(load_games(tmp_path), tmp_path)

    gap = ratings.home_qb_rating - ratings.away_qb_rating
    pd.testing.assert_series_equal(ratings.diff_qb_rating, gap, check_names=False)
    assert ratings.home_qb_rating[0] == ratings.away_qb_rating[0]  # no history yet
