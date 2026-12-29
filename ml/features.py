"""Builds one row of pre-game features per NFL game.

Rule: a feature for game G may only use games played BEFORE G (no data leakage).
Every "diff_" feature is the home team's value minus the away team's value.
"""

from pathlib import Path

import numpy as np
import pandas as pd

RELOCATED = {"OAK": "LV", "SD": "LAC", "STL": "LA"}  # same franchise, new code
WINDOW = 5  # games used for "recent form"
HALFLIFE = 5  # EPA features: a game 5 games ago counts half as much
ELO_K, ELO_HFA, ELO_REVERT = 20, 48, 1 / 3  # update speed, home advantage, season reset
QB_DECAY, QB_PRIOR, QB_PRIOR_PLAYS = 0.97, -0.05, 150  # quarterback rating settings

BASIC = [
    "diff_win_pct_roll",
    "diff_pf_roll",
    "diff_pa_roll",
    "diff_win_pct_season",
    "elo_diff",
    "rest_diff",
    "is_neutral",
]
EPA_STATS = [
    "off_epa",
    "off_success",
    "off_pass_epa",
    "off_rush_epa",
    "off_turnovers",
    "def_epa",
    "def_success",
    "def_turnovers",
]
# the model's inputs
EXTENDED = BASIC + [f"diff_{c}" for c in EPA_STATS] + ["diff_qb_rating", "diff_qb_change"]


def load_games(data_dir, upcoming=None):
    """Finished games, oldest first, plus one week of unplayed games if asked.

    `upcoming` is a (season, week) pair. Unplayed games have no score or home_win.
    """
    games = pd.read_csv(Path(data_dir) / "games.csv", parse_dates=["gameday"])
    finished = games.home_score.notna() & games.away_score.notna()
    keep = finished
    if upcoming is not None:
        season, week = upcoming
        asked = (games.season == season) & (games.week == week)
        if not asked.any():
            raise ValueError(f"no games in {season} week {week}")
        if ((games.season == season) & (games.week < week) & ~finished).any():
            raise ValueError(f"{season} week {week} is too early: earlier games are unfinished")
        keep = finished | asked
    games = games[keep].copy()
    teams = ["home_team", "away_team"]
    games[teams] = games[teams].replace(RELOCATED)
    games = games.sort_values(["gameday", "game_id"]).reset_index(drop=True)
    games["home_win"] = (games.home_score > games.away_score).astype(int)  # ties count as 0
    if upcoming is not None:
        games["home_win"] = games.home_win.where(games.home_score.notna())  # not known yet
    return games


def fill_expected_qbs(games):
    """Give unplayed games with no listed quarterback the team's last starter.

    Sets qb_uncertain on those games, since the starter is our guess.
    """
    games = games.copy()
    games["qb_uncertain"] = False
    last_starter = {}
    for index, game in games.iterrows():
        for side in ["home", "away"]:
            team, qb = game[f"{side}_team"], game[f"{side}_qb_id"]
            if pd.notna(game.home_score):
                if pd.notna(qb):  # a blank must not erase the last known starter
                    last_starter[team] = qb
            elif pd.isna(qb):
                games.loc[index, f"{side}_qb_id"] = last_starter.get(team)
                games.loc[index, "qb_uncertain"] = True
    return games


def one_row_per_team(games):
    """Turn each game into two rows, one from each team's point of view."""
    sides = []
    for me, opponent in [("home", "away"), ("away", "home")]:
        columns = ["game_id", "season", "gameday", f"{me}_team", f"{opponent}_team"]
        side = games[columns + [f"{me}_score", f"{opponent}_score", f"{me}_qb_id"]].copy()
        side.columns = ["game_id", "season", "gameday", "team", "opp", "pf", "pa", "qb_id"]
        sides.append(side)
    return pd.concat(sides)


def add_play_stats(team_games, data_dir):
    """Add what each team's offense did, and what its defense allowed."""
    stats = pd.read_csv(Path(data_dir) / "team_game_stats.csv")
    names = ["epa", "success", "pass_epa", "rush_epa", "turnovers"]
    offense = stats.rename(columns={name: f"off_{name}" for name in names})
    # a team's defense = what the opponent's offense did against it
    defense = stats.rename(columns={"team": "opp", **{name: f"def_{name}" for name in names}})
    team_games = team_games.merge(offense.drop(columns="plays"), on=["game_id", "team"], how="left")
    return team_games.merge(
        defense[["game_id", "opp", "def_epa", "def_success", "def_turnovers"]],
        on=["game_id", "opp"],
        how="left",
    )


def add_recent_form(team_games):
    """Averages over earlier games. Expects rows sorted by team, then date."""
    # shift(1) moves every value down one game, so a row never sees its own result
    by_team = team_games.groupby("team")
    for new, column in [("win_pct_roll", "win"), ("pf_roll", "pf"), ("pa_roll", "pa")]:
        team_games[new] = by_team[column].transform(
            lambda values: values.shift(1).rolling(WINDOW, min_periods=1).mean()
        )
    for column in EPA_STATS:
        team_games[column] = by_team[column].transform(
            lambda values: values.shift(1).ewm(halflife=HALFLIFE).mean()
        )
    return team_games


def add_season_win_pct(team_games):
    """Win share so far this season. Week 1 uses last season's (else 0.5)."""
    team_games["win_pct_season"] = team_games.groupby(["team", "season"])["win"].transform(
        lambda wins: wins.shift(1).expanding().mean()
    )
    last = team_games.groupby(["team", "season"])["win"].mean().rename("prev").reset_index()
    last["season"] += 1
    team_games = team_games.merge(last, on=["team", "season"], how="left")
    team_games["win_pct_season"] = team_games.win_pct_season.fillna(team_games.prev).fillna(0.5)
    return team_games


def team_features(games, data_dir):
    """One row per team per game, holding that team's pre-game statistics."""
    team_games = add_play_stats(one_row_per_team(games), data_dir)
    team_games = team_games.sort_values(["team", "gameday"]).reset_index(drop=True)
    won = (team_games.pf > team_games.pa).astype(float)
    team_games["win"] = won.where(team_games.pf.notna())  # unplayed is not a loss
    team_games = add_recent_form(team_games)
    team_games = add_season_win_pct(team_games)
    # did the team change starting quarterback since its previous game?
    previous_qb = team_games.groupby("team")["qb_id"].shift(1)
    changed = previous_qb.notna() & (team_games.qb_id != previous_qb)
    team_games["qb_change"] = changed.astype(int)
    return team_games


def qb_ratings(games, data_dir):
    """Pre-game ratings of the starting quarterbacks, and the gap between them.

    A rating is recency-weighted EPA per dropback, pulled toward a below-average
    value when the player has little history.
    """
    qb_stats = pd.read_csv(Path(data_dir) / "qb_game_stats.csv")
    stats_by_game = {game_id: rows for game_id, rows in qb_stats.groupby("game_id")}
    total_epa, total_plays, gaps = {}, {}, []
    for game in games.itertuples():
        ratings = []
        for qb in (game.home_qb_id, game.away_qb_id):
            epa = total_epa.get(qb, 0.0) + QB_PRIOR * QB_PRIOR_PLAYS
            ratings.append(epa / (total_plays.get(qb, 0.0) + QB_PRIOR_PLAYS))
        gaps.append((game.game_id, ratings[0] - ratings[1], *ratings))
        # update only AFTER the pre-game rating has been recorded
        if game.game_id in stats_by_game:
            for row in stats_by_game[game.game_id].itertuples():
                total_epa[row.qb_id] = total_epa.get(row.qb_id, 0.0) * QB_DECAY + row.qb_epa_sum
                total_plays[row.qb_id] = total_plays.get(row.qb_id, 0.0) * QB_DECAY + row.dropbacks
    columns = ["game_id", "diff_qb_rating", "home_qb_rating", "away_qb_rating"]
    return pd.DataFrame(gaps, columns=columns)


def elo_ratings(games, before=None):
    """Pre-game Elo rating gap (including home advantage) for each game, in order.

    Pass a list as `before` to also collect each game's (home, away) pre-game ratings.
    """
    elo, season, gaps = {}, None, []
    for game in games.itertuples():
        if game.season != season:  # regress toward the mean each season
            elo = {team: 1500 + (value - 1500) * (1 - ELO_REVERT) for team, value in elo.items()}
            season = game.season
        home, away = elo.get(game.home_team, 1500), elo.get(game.away_team, 1500)
        if before is not None:
            before.append((home, away))
        gap = home - away + (0 if game.location == "Neutral" else ELO_HFA)
        gaps.append(gap)
        if pd.isna(game.home_score):  # unplayed: nothing to learn from yet
            continue
        expected = 1 / (1 + 10 ** (-gap / 400))
        margin = abs(game.home_score - game.away_score)
        multiplier = np.log(margin + 1) * 2.2 / (abs(gap) * 0.001 + 2.2)  # bigger wins move more
        change = ELO_K * multiplier * (game.home_win - expected)
        elo[game.home_team], elo[game.away_team] = home + change, away - change
    return gaps


def build_dataset(data_dir="data", upcoming=None):
    """One row per game with every feature, ready for training or predicting.

    Pass `upcoming` as (season, week) to include that week's unplayed games. Only one
    week at a time, so no team has two unplayed games.
    """
    games = fill_expected_qbs(load_games(data_dir, upcoming))
    ratings = []
    games["elo_diff"] = elo_ratings(games, ratings)
    games[["home_elo", "away_elo"]] = ratings
    team_games = team_features(games, data_dir)
    stats = ["win_pct_roll", "pf_roll", "pa_roll", "win_pct_season", "qb_change"] + EPA_STATS
    dataset = games
    for side in ["home", "away"]:
        names = {"team": f"{side}_team", **{stat: f"{side}_{stat}" for stat in stats}}
        one_side = team_games[["game_id", "team"] + stats].rename(columns=names)
        dataset = dataset.merge(
            one_side, on=["game_id", f"{side}_team"], how="left", validate="one_to_one"
        )
    for stat in stats:
        dataset[f"diff_{stat}"] = dataset[f"home_{stat}"] - dataset[f"away_{stat}"]
    gaps = qb_ratings(games, data_dir)
    dataset = dataset.merge(gaps, on="game_id", how="left", validate="one_to_one")
    dataset["is_neutral"] = (dataset.location == "Neutral").astype(int)
    dataset["rest_diff"] = dataset.home_rest - dataset.away_rest
    # only games where a team has no earlier game at all are dropped
    return dataset.dropna(subset=EXTENDED).reset_index(drop=True)
