"""Tests for the API, on made-up picks and scores in a temporary folder. No network."""

import json
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_factors import random_games
from test_record import AWAY_WON, HOME_WON, TIE, game, save
from test_record import GAMES as RECORD_GAMES
from test_stats import game as dataset_game

from api.main import app, get_store
from api.store import Store
from ml import explain, record
from ml.factors import pick_factors
from ml.stats import pick_stats
from ml.teams import TEAMS
from ml.train import train

KICKOFF = "2025-09-07T13:00:00-04:00"
MADE_AT = "2025-09-02T09:00:00-04:00"


def saved(game_id, week, pick, probability, spread, score=(None, None), season=2025):
    """A made-up game with every column a saved pick has."""
    row = game(game_id, week, pick, probability, spread, score)
    extra = {"season": season, "kickoff": KICKOFF, "qb_uncertain": False, "made_at": MADE_AT}
    return row | extra


# IDs start with the season, as real ones do
OLD = saved("2024_01_old", 1, "H", 0.6, 3, HOME_WON, season=2024)
GAMES = [
    saved("2025_01_split", 1, "A", 0.30, 3, AWAY_WON),  # model right, Vegas wrong
    saved("2025_01_tie", 1, "H", 0.55, -1, TIE),
    saved("2025_01_even", 1, "H", 0.51, 0, HOME_WON),  # no favorite
    saved("2025_02_open", 2, "A", 0.10, 6),  # not played
]


def write(folder, games=GAMES):
    """Save 2024 and 2025 picks, with one games file that holds every score."""
    save(folder, 2024, [OLD])
    save(folder, 2025, games)
    scores = folder / "data" / "games.csv"
    rows = scores.read_text() + f"{OLD['game_id']},20,10\n"
    scores.write_text(rows)


@pytest.fixture
def client(tmp_path):
    """A client whose store is the temporary folder, which starts out empty."""
    app.dependency_overrides[get_store] = lambda: Store(tmp_path / "picks", tmp_path / "data")
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


@pytest.fixture
def filled(client, tmp_path):
    write(tmp_path)
    return client


def detail(client, game_id):
    response = client.get(f"/api/v1/games/{game_id}")
    assert response.status_code == 200
    return response.json()


def test_health_and_ready_are_ok(filled):
    assert filled.get("/health").json() == {"status": "ok"}
    assert filled.get("/ready").json() == {"status": "ready"}


def test_games_default_to_the_latest_week_of_the_latest_season(filled):
    body = filled.get("/api/v1/games").json()

    assert (body["season"], body["week"]) == (2025, 2)
    assert [g["game_id"] for g in body["games"]] == ["2025_02_open"]


def test_week_chooses_another_week(filled):
    body = filled.get("/api/v1/games?week=1").json()

    assert body["week"] == 1
    assert {g["game_id"] for g in body["games"]} == {
        "2025_01_split",
        "2025_01_tie",
        "2025_01_even",
    }


def test_games_are_ordered_by_kickoff(client, tmp_path):
    late = saved("2025_01_a", 1, "H", 0.6, 3) | {"kickoff": "2025-09-08T20:00:00-04:00"}
    write(tmp_path, [late, saved("2025_01_b", 1, "H", 0.6, 3)])

    body = client.get("/api/v1/games").json()

    assert [g["game_id"] for g in body["games"]] == ["2025_01_b", "2025_01_a"]


def test_a_final_game_says_who_was_right(filled):
    result = detail(filled, "2025_01_split")

    assert result["status"] == "final"
    assert (result["away_score"], result["home_score"]) == (20, 10)
    assert result["winner"] == "2025_01_splitA"
    assert result["pick"] == "2025_01_splitA"
    assert result["vegas_pick"] == "2025_01_splitH"
    assert result["disagreement"] is True
    assert (result["model_correct"], result["vegas_correct"]) == (True, False)


def test_a_tie_is_final_with_no_winner_and_nobody_right_or_wrong(filled):
    result = detail(filled, "2025_01_tie")

    assert result["status"] == "final"
    assert result["winner"] is None
    assert (result["model_correct"], result["vegas_correct"]) == (None, None)


def test_a_spread_of_zero_has_no_favorite(filled):
    result = detail(filled, "2025_01_even")

    assert result["vegas_pick"] is None
    assert result["disagreement"] is False
    assert (result["model_correct"], result["vegas_correct"]) == (True, None)


def test_a_game_with_no_spread_has_no_favorite(client, tmp_path):
    write(tmp_path, [saved("2025_01_none", 1, "H", 0.6, None, HOME_WON)])

    result = detail(client, "2025_01_none")

    assert (result["spread_line"], result["vegas_pick"], result["vegas_correct"]) == (None,) * 3


def test_a_pending_game_has_no_result(filled):
    result = detail(filled, "2025_02_open")

    assert result["status"] == "pending"
    for field in ["away_score", "home_score", "winner", "model_correct", "vegas_correct"]:
        assert result[field] is None


def test_game_detail_has_the_saved_pick(filled):
    result = detail(filled, "2025_02_open")

    assert result["confidence"] == pytest.approx(0.90)  # picked the away team
    assert result["home_win_probability"] == pytest.approx(0.10)
    assert result["spread_line"] == 6
    assert result["qb_uncertain"] is False
    assert result["made_at"] == MADE_AT
    assert result["kickoff"] == KICKOFF


def test_the_list_leaves_out_the_detail_fields(filled):
    listed = filled.get("/api/v1/games").json()["games"][0]

    assert not {"spread_line", "qb_uncertain", "made_at"} & listed.keys()


def test_an_older_seasons_game_is_found_by_id(filled):
    assert detail(filled, "2024_01_old")["season"] == 2024


@pytest.mark.parametrize("game_id", ["2025_01_nope", "2023_01_old", "nonsense", "2024_01_split"])
def test_an_unknown_game_is_404(filled, game_id):
    response = filled.get(f"/api/v1/games/{game_id}")

    assert response.status_code == 404
    assert game_id in response.json()["detail"]


def test_a_week_without_picks_is_404(filled):
    response = filled.get("/api/v1/games?week=9")

    assert response.status_code == 404
    assert response.json() == {"detail": "no picks for 2025 week 9"}


@pytest.mark.parametrize("week", ["0", "-1", "abc", "1.5", ""])
def test_an_invalid_week_is_422(filled, week):
    assert filled.get(f"/api/v1/games?week={week}").status_code == 422


def no_picks(folder):
    for path in (folder / "picks").glob("*.csv"):
        path.unlink()


def no_games_file(folder):
    (folder / "data" / "games.csv").unlink()


def empty_games_file(folder):
    (folder / "data" / "games.csv").write_text("")


def binary_picks(folder):
    (folder / "picks" / "2025.csv").write_bytes(b"\xff\xfe\x00\x81")


def picks_is_a_folder(folder):
    (folder / "picks" / "2025.csv").unlink()
    (folder / "picks" / "2025.csv").mkdir()


def games_without_scores(folder):
    (folder / "data" / "games.csv").write_text("game_id\n2025_02_open\n")


def game_listed_twice(folder):
    with (folder / "data" / "games.csv").open("a") as file:
        file.write("2025_02_open,,\n2025_02_open,,\n")


@pytest.mark.parametrize(
    "damage",
    [
        no_picks,
        no_games_file,
        empty_games_file,
        binary_picks,
        picks_is_a_folder,
        games_without_scores,
        game_listed_twice,
    ],
)
def test_unreadable_files_are_503_but_health_stays_ok(filled, tmp_path, damage):
    damage(tmp_path)

    for url in ["/ready", "/api/v1/games", "/api/v1/games/2025_02_open", "/api/v1/record"]:
        response = filled.get(url)
        assert response.status_code == 503, url
        assert response.json()["detail"]
    assert filled.get("/health").status_code == 200


def test_folders_that_do_not_exist_are_503(client):
    assert client.get("/ready").status_code == 503
    assert client.get("/api/v1/games").status_code == 503
    assert client.get("/api/v1/record").status_code == 503
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("column", ["spread_line", "home_team", "home_win_probability"])
def test_a_picks_file_missing_a_column_is_503(filled, tmp_path, column):
    drop_column(tmp_path, column)

    assert filled.get("/api/v1/games").status_code == 503
    assert filled.get("/api/v1/record").status_code == 503


@pytest.mark.parametrize("column", ["made_at", "qb_uncertain"])
def test_ready_is_503_when_games_cannot_be_served(filled, tmp_path, column):
    drop_column(tmp_path, column)

    assert filled.get("/ready").status_code == 503


def test_a_picks_file_with_no_rows_is_not_a_server_error(filled, tmp_path):
    path = tmp_path / "picks" / "2025.csv"
    path.write_text(path.read_text().splitlines()[0] + "\n")

    assert filled.get("/api/v1/games").status_code == 503


def set_value(folder, column, value):
    """Overwrite one column of the first saved pick."""
    path = folder / "picks" / "2025.csv"
    header, first, *rest = [line.split(",") for line in path.read_text().splitlines()]
    first[header.index(column)] = value
    path.write_text("\n".join(",".join(row) for row in [header, first, *rest]) + "\n")


@pytest.mark.parametrize(
    "column, value",
    [
        ("home_win_probability", ""),
        ("home_win_probability", "high"),
        ("pick", ""),
        ("week", ""),
        ("week", "one"),
        ("kickoff", "soon"),
        ("qb_uncertain", ""),
        ("spread_line", "even"),
    ],
)
def test_a_damaged_value_is_503_everywhere(filled, tmp_path, column, value):
    set_value(tmp_path, column, value)

    for url in ["/ready", "/api/v1/games", "/api/v1/games/2025_02_open", "/api/v1/record"]:
        assert filled.get(url).status_code == 503, url


def test_the_cause_of_a_503_is_logged(filled, tmp_path, caplog):
    drop_column(tmp_path, "made_at")

    filled.get("/ready")

    assert "missing columns" in caplog.text


def test_the_store_reads_the_repository_folders_by_default():
    store = Store()

    assert (store.picks_dir.name, store.data_dir.name) == ("picks", "data")
    assert (store.picks_dir.parent / "api").is_dir()


def drop_column(folder, column):
    path = folder / "picks" / "2025.csv"
    header, *rows = [line.split(",") for line in path.read_text().splitlines()]
    at = header.index(column)
    kept = [",".join(row[:at] + row[at + 1 :]) for row in [header, *rows]]
    path.write_text("\n".join(kept) + "\n")


def snapshot(folder):
    """Every file and folder, with each file's contents and time of last change."""
    return {
        path: (path.read_bytes(), path.stat().st_mtime_ns) if path.is_file() else None
        for path in folder.rglob("*")
    }


def test_requests_never_change_any_file(filled, tmp_path):
    before = snapshot(tmp_path)

    for url in [
        "/health",
        "/ready",
        "/api/v1/games",
        "/api/v1/games?week=1",
        "/api/v1/games?week=9",
        "/api/v1/games/2024_01_old",
        "/api/v1/games/2025_01_nope",
        "/api/v1/record",
    ]:
        filled.get(url)

    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_writing_methods_are_not_allowed(filled, method):
    assert filled.request(method, "/api/v1/games").status_code == 405
    assert filled.request(method, "/api/v1/games/2025_02_open").status_code == 405
    assert filled.request(method, "/api/v1/record").status_code == 405


# the fields of one record, in the order of the report's columns after the week
COUNTS = [
    "picks",
    "judged",
    "model_correct",
    "vegas_correct",
    "model_brier",
    "disagreements",
    "disagreements_judged",
    "model_correct_on_disagreements",
    "vegas_correct_on_disagreements",
]


def counts(*values):
    return dict(zip(COUNTS, values, strict=True))


def write_record_games(folder):
    """The games from test_record (with a tie, a spread of 0 and unplayed ones)."""
    extra = {"season": 2025, "kickoff": KICKOFF, "qb_uncertain": False, "made_at": MADE_AT}
    write(folder, [row | extra for row in RECORD_GAMES])


def test_record_counts_each_week_and_the_season(client, tmp_path):
    write_record_games(tmp_path)

    response = client.get("/api/v1/record")

    assert response.status_code == 200
    assert response.json() == {
        "season": 2025,
        "total": counts(10, 7, 3, 4, pytest.approx(1.9955 / 8), 7, 5, 2, 3),
        "weeks": [
            {"week": 1} | counts(5, 4, 3, 2, pytest.approx(0.5 / 4), 4, 3, 2, 1),
            {"week": 2} | counts(5, 3, 0, 2, pytest.approx(1.4955 / 4), 3, 2, 0, 2),
        ],
    }


def report_row(label, c):
    """The report's table row for these counts."""

    def of(right, judged):
        return f"{c[right]} of {c[judged]}" if c[judged] else "-"

    brier = "-" if c["model_brier"] is None else f"{c['model_brier']:.3f}"
    return (
        f"| {label} | {c['picks']} | {of('model_correct', 'judged')} "
        f"| {of('vegas_correct', 'judged')} | {brier} | {c['disagreements']} "
        f"| {of('model_correct_on_disagreements', 'disagreements_judged')} "
        f"| {of('vegas_correct_on_disagreements', 'disagreements_judged')} |"
    )


def test_record_agrees_with_the_markdown_report(client, tmp_path):
    write_record_games(tmp_path)
    record.main(data_dir=tmp_path / "data", picks_dir=tmp_path / "picks", download=False)
    text = (tmp_path / "picks" / "2025-record.md").read_text(encoding="utf-8")
    table = text.split("## Disagreements")[0].splitlines()

    body = client.get("/api/v1/record").json()

    expected = [report_row(week["week"], week) for week in body["weeks"]]
    expected.append(report_row("**Season**", body["total"]))
    assert [line for line in table if line.startswith("| ")][1:] == expected


def test_record_covers_only_the_latest_season(filled):
    body = filled.get("/api/v1/record").json()

    # the finished 2024 game is in neither the total nor the weeks
    assert body["season"] == 2025
    brier = pytest.approx((0.3**2 + 0.49**2) / 2)  # the split and even games
    assert body["total"] == counts(4, 1, 1, 0, brier, 3, 1, 1, 0)
    assert [(week["week"], week["picks"]) for week in body["weeks"]] == [(1, 3), (2, 1)]
    assert body["weeks"][1]["model_brier"] is None  # nothing finished in week 2


def test_record_lists_weeks_in_number_order(client, tmp_path):
    games = [saved(f"2025_{week}_g", week, "H", 0.6, 3) for week in (10, 2, 1)]
    write(tmp_path, games)

    body = client.get("/api/v1/record").json()

    assert [week["week"] for week in body["weeks"]] == [1, 2, 10]


def test_openapi_lists_the_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert set(paths) == {
        "/health",
        "/ready",
        "/api/v1/games",
        "/api/v1/games/{game_id}",
        "/api/v1/record",
    }
    assert all(set(operations) == {"get"} for operations in paths.values())


EXPLAINED_ID = "2025_01_DAL_KC"
EXPLAINED_URL = f"/api/v1/games/{EXPLAINED_ID}"


def explained(**changes):
    """A made-up pick with what an explanation is written from. Team codes must be real."""
    row = saved(EXPLAINED_ID, 1, "H", 0.7, 3) | {"home_team": "KC", "away_team": "DAL"}
    row |= {
        "pick": "KC",
        "factors": json.dumps([{"factor": "rest", "favors": "KC", "push": 0.3}]),
        "stats": json.dumps({"home": {"record": "1-0"}, "away": {"record": "0-1"}}),
    }
    return row | changes


def entry_for(row, text="KC is favored."):
    """The parts of a saved explanation that the API reads."""
    return {"saved_pick": explain.saved_pick(SimpleNamespace(**row)), "text": text}


def write_explanations(folder, content, season=2025):
    path = folder / "picks" / f"{season}-explanations.json"
    path.write_text(json.dumps(content), encoding="utf-8")


def test_a_saved_explanation_is_returned_with_its_game(client, tmp_path):
    write(tmp_path, [explained()])
    write_explanations(tmp_path, {EXPLAINED_ID: entry_for(explained())})

    assert detail(client, EXPLAINED_ID)["explanation"] == "KC is favored."


def test_the_list_leaves_out_the_explanation(client, tmp_path):
    write(tmp_path, [explained()])
    write_explanations(tmp_path, {EXPLAINED_ID: entry_for(explained())})

    assert "explanation" not in client.get("/api/v1/games").json()["games"][0]


def test_there_is_no_explanation_without_a_file(client, tmp_path):
    write(tmp_path, [explained()])

    assert detail(client, EXPLAINED_ID)["explanation"] is None


@pytest.mark.parametrize(
    "content",
    [
        {},
        {"another game": entry_for(explained())},
        {EXPLAINED_ID: "not an entry"},
        {EXPLAINED_ID: {"text": "no saved pick"}},
        {EXPLAINED_ID: {"saved_pick": entry_for(explained())["saved_pick"]}},  # no text
        {EXPLAINED_ID: entry_for(explained(), text=None)},
        {EXPLAINED_ID: entry_for(explained(), text=5)},
        ["not a table of games"],
    ],
)
def test_there_is_no_explanation_without_a_usable_entry(client, tmp_path, content):
    write(tmp_path, [explained()])
    write_explanations(tmp_path, content)

    assert detail(client, EXPLAINED_ID)["explanation"] is None


@pytest.mark.parametrize(
    "change",
    [
        {"home_win_probability": 0.8},
        {"home_win_probability": 0.7001},  # would read the same, but the pick was redone
        {"pick": "DAL", "home_win_probability": 0.3},
        {"qb_uncertain": True},
        {"stats": json.dumps({"home": {"record": "2-0"}, "away": {"record": "0-2"}})},
    ],
)
def test_an_explanation_of_an_older_pick_is_not_shown(client, tmp_path, change):
    write(tmp_path, [explained(**change)])
    write_explanations(tmp_path, {EXPLAINED_ID: entry_for(explained())})

    assert detail(client, EXPLAINED_ID)["explanation"] is None


@pytest.mark.parametrize("column", ["factors", "stats"])
@pytest.mark.parametrize("value", [None, "not json", "5"])
def test_a_pick_with_damaged_numbers_is_unexplained(client, tmp_path, column, value):
    write(tmp_path, [explained(**{column: value})])
    write_explanations(tmp_path, {EXPLAINED_ID: entry_for(explained())})

    assert detail(client, EXPLAINED_ID)["explanation"] is None


@pytest.mark.parametrize("column", ["factors", "stats"])
def test_a_picks_file_from_before_the_numbers_is_served_unexplained(client, tmp_path, column):
    write(tmp_path, [explained()])
    write_explanations(tmp_path, {EXPLAINED_ID: entry_for(explained())})
    path = tmp_path / "picks" / "2025.csv"
    pd.read_csv(path).drop(columns=column).to_csv(path, index=False)

    assert detail(client, EXPLAINED_ID)["explanation"] is None


@pytest.mark.parametrize("damage", [b"{half a fi", b"\xff\xfe\x00\x81", None])
def test_a_damaged_explanations_file_does_not_take_the_api_down(client, tmp_path, damage):
    write(tmp_path, [explained()])
    path = tmp_path / "picks" / "2025-explanations.json"
    if damage is None:
        path.mkdir()  # can't be opened as a file
    else:
        path.write_bytes(damage)

    assert detail(client, EXPLAINED_ID)["explanation"] is None
    for url in ["/ready", "/api/v1/games", "/api/v1/record"]:
        assert client.get(url).status_code == 200, url


def test_an_explanation_still_shows_after_the_wording_rules_change(client, tmp_path, monkeypatch):
    write(tmp_path, [explained()])
    write_explanations(tmp_path, {EXPLAINED_ID: entry_for(explained())})
    monkeypatch.setattr(explain, "STRENGTHS", [(0.0, "huge")])
    monkeypatch.setattr(explain, "WORDING", {"rest": "days off"})

    assert detail(client, EXPLAINED_ID)["explanation"] == "KC is favored."


def test_a_finished_game_keeps_its_explanation(client, tmp_path):
    write(tmp_path, [explained(home_score=20, away_score=10)])
    write_explanations(tmp_path, {EXPLAINED_ID: entry_for(explained())})

    result = detail(client, EXPLAINED_ID)

    assert (result["status"], result["explanation"]) == ("final", "KC is favored.")


def test_an_explanation_written_by_ml_explain_is_shown(client, tmp_path):
    """The two sides agree on what is saved, using a fake Claude client."""
    write(tmp_path, [explained()])
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="From the fake.")],
        stop_reason="end_turn",
        model="fake-model",
        usage=SimpleNamespace(input_tokens=1, output_tokens=1),
    )
    fake = SimpleNamespace()
    fake.beta = SimpleNamespace(messages=SimpleNamespace(create=lambda **request: response))

    explain.main(picks_dir=tmp_path / "picks", client=fake, now=datetime.fromisoformat(MADE_AT))

    assert detail(client, EXPLAINED_ID)["explanation"] == "From the fake."


FACTOR = {"factor": "rest", "favors": "KC", "push": 0.3}
TEAM = {
    "record": "10-5",
    "elo_rating": 1600,
    "elo_rank": "5th of 32",
    "points_per_game_last_5": 24.2,
    "points_allowed_per_game_last_5": 17.0,
    "quarterback": "Made Up",
    "quarterback_rank": "3rd of 32",
}
NUMBERS = {"factors": [FACTOR], "stats": {"home": TEAM, "away": TEAM}}


def with_numbers(**changes):
    """A pick with complete factors and stats, as JSON text."""
    saved_text = {column: json.dumps(value) for column, value in NUMBERS.items()}
    return explained(**saved_text | changes)


def test_game_detail_has_the_saved_factors_and_stats(client, tmp_path):
    write(tmp_path, [with_numbers()])

    result = detail(client, EXPLAINED_ID)

    assert {column: result[column] for column in NUMBERS} == NUMBERS


def test_the_list_leaves_out_factors_and_stats(client, tmp_path):
    write(tmp_path, [with_numbers()])

    listed = client.get("/api/v1/games").json()["games"][0]

    assert not NUMBERS.keys() & listed.keys()


def assert_only_null(client, column):
    """The game is served, with this one of factors and stats null and the other intact."""
    result = detail(client, EXPLAINED_ID)

    assert {name: result[name] for name in NUMBERS} == NUMBERS | {column: None}


@pytest.mark.parametrize("column", ["factors", "stats"])
def test_numbers_from_a_missing_column_are_null(client, tmp_path, column):
    write(tmp_path, [with_numbers()])
    path = tmp_path / "picks" / "2025.csv"
    pd.read_csv(path).drop(columns=column).to_csv(path, index=False)

    assert_only_null(client, column)


@pytest.mark.parametrize(
    "column, value",
    [
        ("factors", None),
        ("factors", "not json"),
        ("factors", "5"),
        ("factors", json.dumps(FACTOR)),  # not in a list
        ("factors", json.dumps([{"factor": "rest", "favors": "KC"}])),
        ("factors", json.dumps([FACTOR | {"push": "hard"}])),
        ("stats", None),
        ("stats", "not json"),
        ("stats", "[]"),
        ("stats", json.dumps({"home": TEAM})),
        ("stats", json.dumps({"home": TEAM, "away": {"record": "0-1"}})),
        ("stats", json.dumps({"home": TEAM, "away": TEAM | {"elo_rating": "high"}})),
        ("factors", json.dumps([FACTOR | {"push": float("nan")}])),
        (
            "stats",
            json.dumps({"home": TEAM, "away": TEAM | {"points_per_game_last_5": float("inf")}}),
        ),
    ],
)
def test_unusable_numbers_are_null(client, tmp_path, column, value):
    write(tmp_path, [with_numbers(**{column: value})])

    assert_only_null(client, column)


def test_factors_written_by_pick_factors_are_returned_unchanged(client, tmp_path):
    games = random_games(40, seed=0).assign(home_team="KC", away_team="DAL")
    games["home_win"] = (games.elo_diff > 0).astype(int)
    [factors] = pick_factors(train(games), games.head(1))
    write(tmp_path, [explained(factors=json.dumps(factors))])

    assert factors  # an empty list would prove nothing
    assert detail(client, EXPLAINED_ID)["factors"] == factors


def test_stats_written_by_pick_stats_are_returned_unchanged(client, tmp_path):
    row = dataset_game(
        "KC", "DAL", None, None, week=1, home_qb_name="Made Up", away_qb_name=None
    )  # the away starter is a guess
    [text] = pick_stats(pd.DataFrame([row]), 2025, 1).values()
    write(tmp_path, [explained(stats=text)])

    stats = detail(client, EXPLAINED_ID)["stats"]

    assert stats == json.loads(text)
    assert (stats["away"]["quarterback"], stats["away"]["quarterback_rank"]) == (None, None)


def names(game):
    return game["away_team_name"], game["home_team_name"]


def test_both_endpoints_give_the_full_team_names(client, tmp_path):
    write(tmp_path, [explained()])

    listed = client.get("/api/v1/games").json()["games"][0]

    assert names(listed) == ("Dallas Cowboys", "Kansas City Chiefs")
    assert names(detail(client, EXPLAINED_ID)) == ("Dallas Cowboys", "Kansas City Chiefs")


def test_an_unknown_team_code_is_its_own_name(client, tmp_path):
    write(tmp_path, [explained(away_team="XYZ")])

    listed = client.get("/api/v1/games").json()["games"][0]

    assert names(listed) == ("XYZ", "Kansas City Chiefs")
    assert names(detail(client, EXPLAINED_ID)) == ("XYZ", "Kansas City Chiefs")


# the 32 codes NFLverse uses today, listed here so that one dropped from TEAMS is noticed
CURRENT_CODES = """
    ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC
    LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS
""".split()


def test_every_current_team_code_has_a_name():
    assert [code for code in CURRENT_CODES if not TEAMS.get(code)] == []
