# Model selection

Three models were compared in the project pick-six grew out of. All predict whether the home team wins, using pre-game features.

## How they were compared

- Settings and the final model were chosen using only 1999-2022: each season from 2013 to 2022 was predicted by a model trained on all earlier seasons. The lowest log loss won.
- The test games (2023 to November 15, 2026) played no part in any choice.

## Results

Each model was tried with a basic and an extended set of features. The extended set had the lower log loss for all three, so the table shows those results.

| Model | Log loss, 2013-2022 (used to choose) | Test accuracy | Test log loss | Test Brier |
|---|---|---|---|---|
| **Logistic regression** | **0.6234** | 64.0% | 0.6226 | 0.2172 |
| Random forest | 0.6246 | 65.0% | 0.6261 | 0.2184 |
| Gradient boosting | 0.6255 | 64.4% | 0.6238 | 0.2174 |
| Vegas favorite | | 68.0% | | |

For log loss and Brier score, lower is better.

## Why logistic regression

- It had the best log loss when choosing. Log loss rewards good probabilities, which matter because each pick is shown with a confidence.
- The three models are very close: one point of accuracy is about 10 of 1,004 games.
- Each feature's contribution to a pick can be calculated directly (weight times scaled value), which the explanations will use. Overlapping features share credit, so a single weight can look counterintuitive.

Random forest scored higher on test accuracy, but switching to it for that reason would mean choosing with the test games, and the test score would no longer be a fair estimate.

Only the chosen model is in this repository, so the comparison can't be rerun from here.
