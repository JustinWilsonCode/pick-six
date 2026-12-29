"""Train the model, score it on later seasons and save it.

Run (after python -m ml.data):  python -m ml.train

Logistic regression was chosen over two tree models; see docs/model-selection.md.
"""

from pathlib import Path

import joblib
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.features import EXTENDED, build_dataset

TEST_START = 2023  # this season and later are held out for testing
TEST_END = "2026-11-15"  # fixed, so the test always covers the same games
C = 0.1  # regularization strength, chosen by cross-validation on earlier seasons
MODEL_PATH = Path("models/model.joblib")


def split(dataset):
    """Earlier seasons for training, later seasons for testing."""
    training = dataset[dataset.season < TEST_START]
    test = dataset[(dataset.season >= TEST_START) & (dataset.gameday <= TEST_END)]
    return training, test


def train(games):
    """Fit the model. Only the columns in EXTENDED are inputs, never the spread."""
    # scaling puts every feature on a similar range, so their weights are comparable
    model = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=2000))
    return model.fit(games[EXTENDED], games.home_win)


def evaluate(model, games):
    """Score the model's home-win probabilities on games it did not train on."""
    probability = model.predict_proba(games[EXTENDED])[:, 1]
    return {
        "accuracy": accuracy_score(games.home_win, probability > 0.5),
        "log_loss": log_loss(games.home_win, probability),
        "brier": brier_score_loss(games.home_win, probability),
    }


def main(data_dir="data", model_path=MODEL_PATH):
    training, test = split(build_dataset(data_dir))
    model = train(training)
    scores = evaluate(model, test)

    print(f"training games: {len(training)}")
    print(f"test games:     {len(test)}")
    print(f"accuracy:       {scores['accuracy']:.1%}")
    print(f"log loss:       {scores['log_loss']:.4f}")
    print(f"Brier score:    {scores['brier']:.4f}")

    Path(model_path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path)
    print(f"model saved to {model_path}")


if __name__ == "__main__":
    main()
