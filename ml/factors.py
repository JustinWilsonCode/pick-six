"""What pushed the model toward each team.

Logistic regression adds up weight x scaled value for every feature, plus a starting
point (the intercept). Those terms are added together in a few plain groups.
"""

from ml.features import ELO_HFA, EPA_STATS, EXTENDED

GROUPS = {
    "team rating": ["elo_diff"],
    "win record": ["diff_win_pct_roll", "diff_win_pct_season"],
    "recent scoring": ["diff_pf_roll", "diff_pa_roll"],
    # offense and defense together. Their stats overlap, so this can still favor the team
    # with the weaker numbers: it is the model's adjustment, not a measure of who played better
    "play efficiency": [f"diff_{stat}" for stat in EPA_STATS],
    "quarterback": ["diff_qb_rating", "diff_qb_change"],
    "rest": ["rest_diff"],
}


def pick_factors(model, games):
    """For each game, the factors behind the model's probability, strongest first.

    A factor's push is in log-odds: all of a game's pushes, counted toward the home
    team, add up to the number the model turns into its home-win probability.
    """
    scaler = model.named_steps["standardscaler"]
    regression = model.named_steps["logisticregression"]
    terms = scaler.transform(games[EXTENDED]) * regression.coef_[0]
    column = {name: terms[:, index] for index, name in enumerate(EXTENDED)}
    pushes = {group: sum(column[name] for name in names) for group, names in GROUPS.items()}
    # the starting point is mostly home advantage, which a neutral site takes away
    venue = regression.intercept_[0] + column["is_neutral"]
    # elo_diff leaves out its home bonus at a neutral site, which would count against the
    # home team's rating. Move that effect to the venue, so the rating compares only teams
    elo = EXTENDED.index("elo_diff")
    bonus = regression.coef_[0][elo] * ELO_HFA / scaler.scale_[elo]
    moved = bonus * games.is_neutral.to_numpy()
    pushes["team rating"] = pushes["team rating"] + moved
    venue = venue - moved

    results = []
    for row, game in enumerate(games.itertuples()):
        toward_home = {group: values[row] for group, values in pushes.items()}
        toward_home["neutral site" if game.is_neutral else "home field"] = venue[row]
        factors = [
            {
                "factor": name,
                "favors": game.home_team if push > 0 else game.away_team,
                "push": round(abs(float(push)), 3),
            }
            for name, push in toward_home.items()
        ]
        factors = [factor for factor in factors if factor["push"] > 0]  # drop what did nothing
        results.append(sorted(factors, key=lambda factor: factor["push"], reverse=True))
    return results
