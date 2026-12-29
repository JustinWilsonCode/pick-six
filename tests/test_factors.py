"""Tests for ml.factors, using a model trained on made-up feature values."""

import numpy as np
import pandas as pd
import pytest

from ml.factors import GROUPS, pick_factors
from ml.features import ELO_HFA, EXTENDED
from ml.train import train


def random_games(rows, seed):
    """Random features. Every fourth game is at a neutral site."""
    rng = np.random.default_rng(seed)
    games = pd.DataFrame(rng.normal(size=(rows, len(EXTENDED))), columns=EXTENDED)
    games["is_neutral"] = (np.arange(rows) % 4 == 0).astype(int)
    return games.assign(home_team="KC", away_team="BUF")


@pytest.fixture(scope="module")
def model():
    """A real pipeline, where a high elo_diff helps the home team win."""
    games = random_games(200, seed=0)
    noise = np.random.default_rng(1).normal(size=len(games))
    games["home_win"] = (2 * games.elo_diff + noise + 0.5 > 0).astype(int)
    return train(games)


def toward_home(factors, home_team):
    """A game's pushes added up: plus for the home team, minus for the away team."""
    return sum(f["push"] if f["favors"] == home_team else -f["push"] for f in factors)


def test_every_model_input_is_counted_exactly_once():
    grouped = [name for names in GROUPS.values() for name in names]

    # is_neutral is not in a group: it goes with the home field / neutral site factor
    assert sorted(grouped + ["is_neutral"]) == sorted(EXTENDED)


def test_pushes_add_up_to_the_models_probability(model):
    games = random_games(8, seed=2)  # games 0 and 4 are at neutral sites

    totals = [toward_home(factors, "KC") for factors in pick_factors(model, games)]

    # each push is rounded to 3 decimals, so allow for that
    assert totals == pytest.approx(list(model.decision_function(games[EXTENDED])), abs=0.005)
    probabilities = 1 / (1 + np.exp(-np.array(totals)))
    assert probabilities == pytest.approx(model.predict_proba(games[EXTENDED])[:, 1], abs=0.002)


def test_factors_are_listed_strongest_first(model):
    for factors in pick_factors(model, random_games(8, seed=2)):
        pushes = [factor["push"] for factor in factors]
        assert pushes == sorted(pushes, reverse=True)
        assert all(push > 0 for push in pushes)  # a push is a size; "favors" says which way


@pytest.mark.parametrize("elo_diff, favored", [(3, "KC"), (-3, "BUF")])
def test_a_factor_names_the_team_it_favors(model, elo_diff, favored):
    game = random_games(1, seed=2).assign(elo_diff=elo_diff, is_neutral=0)

    [factors] = pick_factors(model, game)

    assert factors[0]["factor"] == "team rating"  # by far the strongest in this model
    assert factors[0]["favors"] == favored
    assert {factor["favors"] for factor in factors} <= {"KC", "BUF"}


@pytest.mark.parametrize(
    "is_neutral, label, other",
    [(0, "home field", "neutral site"), (1, "neutral site", "home field")],
)
def test_the_venue_factor_is_labelled_by_where_the_game_is(model, is_neutral, label, other):
    game = random_games(1, seed=2).assign(is_neutral=is_neutral)

    [factors] = pick_factors(model, game)

    names = [factor["factor"] for factor in factors]
    assert label in names
    assert other not in names


def test_a_factor_that_did_nothing_is_left_out():
    games = random_games(40, seed=0).assign(rest_diff=0.0)  # never differs, so no weight
    games["home_win"] = (games.elo_diff > 0).astype(int)

    [factors] = pick_factors(train(games), games.head(1))

    assert "rest" not in [factor["factor"] for factor in factors]


def test_a_neutral_site_does_not_count_against_the_home_teams_rating(model):
    game = random_games(1, seed=2).assign(elo_diff=3.0)
    neutral = game.assign(is_neutral=1)
    at_home = game.assign(is_neutral=0, elo_diff=3.0 + ELO_HFA)  # same teams, home bonus added

    rating = [
        next(f for f in factors if f["factor"] == "team rating")
        for factors in pick_factors(model, pd.concat([neutral, at_home]))
    ]

    assert rating[0] == rating[1]
