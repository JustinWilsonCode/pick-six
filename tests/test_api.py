"""Tests for the API, on made-up picks and scores in a temporary folder. No network."""

import pytest
from fastapi.testclient import TestClient
from test_record import AWAY_WON, HOME_WON, TIE, game, save
from test_record import GAMES as RECORD_GAMES

from api.main import app, get_store
from api.store import Store
from ml import record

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
        "total": counts(10, 7, 3, 4, 7, 5, 2, 3),
        "weeks": [
            {"week": 1} | counts(5, 4, 3, 2, 4, 3, 2, 1),
            {"week": 2} | counts(5, 3, 0, 2, 3, 2, 0, 2),
        ],
    }


def report_row(label, c):
    """The report's table row for these counts."""

    def of(right, judged):
        return f"{c[right]} of {c[judged]}" if c[judged] else "-"

    return (
        f"| {label} | {c['picks']} | {of('model_correct', 'judged')} "
        f"| {of('vegas_correct', 'judged')} | {c['disagreements']} "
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
    assert body["total"] == counts(4, 1, 1, 0, 3, 1, 1, 0)
    assert [(week["week"], week["picks"]) for week in body["weeks"]] == [(1, 3), (2, 1)]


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
