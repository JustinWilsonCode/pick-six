"""The plain numbers behind a game, saved with each pick so explanations can quote them."""

import json

import pandas as pd


def records(finished):
    """Each team's wins-losses (and ties, if any) over these games."""
    counts = {}
    for game in finished.itertuples():
        margin = game.home_score - game.away_score
        for team, result in [(game.home_team, margin), (game.away_team, -margin)]:
            tally = counts.setdefault(team, [0, 0, 0])
            tally[0 if result > 0 else 1 if result < 0 else 2] += 1
    return {
        team: f"{won}-{lost}-{tied}" if tied else f"{won}-{lost}"
        for team, (won, lost, tied) in counts.items()
    }


def ordinal(number):
    """1 -> 1st, 2 -> 2nd, 11 -> 11th."""
    ending = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{'th' if number % 100 in (11, 12, 13) else ending}"


def ranks(games, column):
    """Where each team stands among all the teams playing this week; 1st is the highest."""
    values = {}
    for game in games.to_dict("records"):
        for side in ["home", "away"]:
            values[game[f"{side}_team"]] = game[f"{side}_{column}"]
    places = pd.Series(values).rank(ascending=False, method="min")
    return {team: f"{ordinal(int(place))} of {len(places)}" for team, place in places.items()}


def pick_stats(dataset, season, week):
    """For each game in a week, both teams' numbers as they stood before it, as JSON."""
    this_season = dataset[dataset.season == season]
    games = this_season[this_season.week == week]
    record = records(this_season[(this_season.week < week) & this_season.home_score.notna()])
    elo_rank, qb_rank = ranks(games, "elo"), ranks(games, "qb_rating")

    results = {}
    for game in games.to_dict("records"):
        sides = {}
        for side in ["home", "away"]:
            team = game[f"{side}_team"]
            name = game.get(f"{side}_qb_name")  # blank when the starter is our guess
            sides[side] = {
                "record": record.get(team, "0-0"),
                "elo_rating": round(float(game[f"{side}_elo"])),
                "elo_rank": elo_rank[team],
                "points_per_game_last_5": round(float(game[f"{side}_pf_roll"]), 1),
                "points_allowed_per_game_last_5": round(float(game[f"{side}_pa_roll"]), 1),
                "quarterback": name if pd.notna(name) else None,
                # a guessed starter's rank would point to a team we may not name
                "quarterback_rank": qb_rank[team] if pd.notna(name) else None,
            }
        results[game["game_id"]] = json.dumps(sides)
    return results
