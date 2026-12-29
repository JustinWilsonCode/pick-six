"""Tests for ml.train, using made-up feature values."""

import joblib
import numpy as np
import pandas as pd
import pytest

from ml import train
from ml.features import EXTENDED


def make_dataset(rows=60):
    """Random features, where the home team tends to win when elo_diff is high."""
    rng = np.random.default_rng(0)
    dataset = pd.DataFrame(rng.normal(size=(rows, len(EXTENDED))), columns=EXTENDED)
    dataset["home_win"] = (dataset.elo_diff + rng.normal(size=rows) > 0).astype(int)
    dataset["season"] = np.where(np.arange(rows) < rows // 2, 2022, 2023)
    dataset["spread_line"] = rng.normal(size=rows)
    dataset["gameday"] = pd.Timestamp("2024-09-08")
    return dataset


def test_test_games_are_all_later_than_training_games():
    training, test = train.split(make_dataset())

    assert training.season.max() < test.season.min()
    assert len(training) + len(test) == 60


def test_games_after_the_test_period_are_left_out():
    dataset = make_dataset(rows=4).assign(
        season=[2022, 2023, 2026, 2026],
        gameday=pd.to_datetime(["2022-09-11", "2023-09-10", train.TEST_END, "2026-11-22"]),
    )

    training, test = train.split(dataset)

    assert (list(training.season), list(test.season)) == ([2022], [2023, 2026])


def test_the_spread_is_not_a_model_input():
    model = train.train(make_dataset())

    assert list(model.feature_names_in_) == EXTENDED
    assert "spread_line" not in EXTENDED


def test_evaluate_scores_the_home_win_probabilities():
    class StubModel:
        def predict_proba(self, features):
            home = np.array([0.8, 0.3, 0.4, 0.1])
            return np.column_stack([1 - home, home])

    games = make_dataset(rows=4).assign(home_win=[1, 0, 1, 0])

    scores = train.evaluate(StubModel(), games)

    assert scores["accuracy"] == 0.75
    assert scores["log_loss"] == pytest.approx(-np.log([0.8, 0.7, 0.4, 0.9]).mean())
    assert scores["brier"] == pytest.approx((0.2**2 + 0.3**2 + 0.6**2 + 0.1**2) / 4)


def test_main_trains_before_2023_and_tests_from_2023_on(tmp_path, monkeypatch):
    dataset = make_dataset(rows=4).assign(season=[2021, 2022, 2023, 2024])
    seasons = {}

    def fake_train(games):
        seasons["train"] = list(games.season)
        return "stub model"

    def fake_evaluate(model, games):
        seasons["evaluate"] = list(games.season)
        return {"accuracy": 0.5, "log_loss": 0.7, "brier": 0.25}

    monkeypatch.setattr(train, "build_dataset", lambda data_dir: dataset)
    monkeypatch.setattr(train, "train", fake_train)
    monkeypatch.setattr(train, "evaluate", fake_evaluate)

    train.main(model_path=tmp_path / "model.joblib")

    assert seasons == {"train": [2021, 2022], "evaluate": [2023, 2024]}


def test_a_saved_model_gives_the_same_probabilities(tmp_path, monkeypatch):
    dataset = make_dataset()
    monkeypatch.setattr(train, "build_dataset", lambda data_dir: dataset)
    path = tmp_path / "models" / "model.joblib"

    train.main(model_path=path)

    expected = train.train(train.split(dataset)[0]).predict_proba(dataset[EXTENDED])
    np.testing.assert_allclose(joblib.load(path).predict_proba(dataset[EXTENDED]), expected)
