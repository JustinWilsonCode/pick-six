"""Tests for the Postgres copy of the picks, on the made-up files from test_api.

Tests that take `database` need TEST_DATABASE_URL, and overwrite the tables there.
No network except to that database.
"""

import os
import socket

import pandas as pd
import psycopg
import pytest
from fastapi.testclient import TestClient
from test_api import (
    EXPLAINED_ID,
    GAMES,
    OLD,
    binary_picks,
    entry_for,
    game_listed_twice,
    no_games_file,
    no_picks,
    saved,
    with_numbers,
    write,
    write_explanations,
)
from test_record import HOME_WON

from api import load
from api.database import DatabaseStore, connect
from api.main import app, get_store
from api.store import NotReady, Store

UNREACHABLE = "postgresql://postgres:secret@127.0.0.1:1/postgres"  # nothing listens on port 1

# a winter kickoff, five hours behind UTC where the September ones are four
JANUARY = saved("2025_18_last", 18, "H", 0.6, 3, HOME_WON) | {
    "kickoff": "2026-01-04T13:00:00-05:00"
}
EXAMPLE = [with_numbers(), *GAMES, JANUARY]

URLS = [
    "/ready",
    "/api/v1/games",
    "/api/v1/games?week=1",
    "/api/v1/games?week=9",  # no picks that week
    "/api/v1/games/2025_01_nope",
    "/api/v1/record",
    *[f"/api/v1/games/{row['game_id']}" for row in [OLD, *EXAMPLE]],
]


@pytest.fixture
def database(monkeypatch):
    """The URL of an empty test database, which the API is set to use."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    with connect(url) as connection:
        connection.execute("DROP TABLE IF EXISTS results, explanations, picks")
    monkeypatch.setenv("DATABASE_URL", url)
    return url


def files(folder):
    return Store(folder / "picks", folder / "data")


def write_example(folder, games=EXAMPLE):
    write(folder, games)
    write_explanations(folder, {EXPLAINED_ID: entry_for(with_numbers())})


def answers():
    """The API's status and exact body for each URL, from whatever get_store picks."""
    client = TestClient(app, raise_server_exceptions=False)
    responses = {url: client.get(url) for url in URLS}
    return {url: (response.status_code, response.text) for url, response in responses.items()}


def file_answers(folder):
    """The same, read from the files in a folder."""
    app.dependency_overrides[get_store] = lambda: files(folder)
    try:
        return answers()
    finally:
        app.dependency_overrides.clear()


def detail(game_id):
    return TestClient(app).get(f"/api/v1/games/{game_id}").json()


# Without a database


@pytest.mark.parametrize("url", [None, ""])
def test_the_files_are_used_without_a_database_url(monkeypatch, url):
    if url is None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", url)

    assert type(get_store()) is Store


def test_the_database_is_used_with_a_database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE)

    store = get_store()

    assert isinstance(store, DatabaseStore)
    assert store.url == UNREACHABLE


def test_an_unreachable_database_is_503_but_health_stays_ok(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE)
    client = TestClient(app, raise_server_exceptions=False)

    for url in ["/ready", "/api/v1/games", f"/api/v1/games/{EXPLAINED_ID}", "/api/v1/record"]:
        response = client.get(url)
        assert response.status_code == 503, url
        # the answer doesn't repeat the address or password
        assert response.json() == {"detail": "the database can't be read"}
    assert client.get("/health").status_code == 200


def test_loading_needs_a_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(SystemExit, match="DATABASE_URL"):
        load.main()


def test_damaged_files_stop_a_load_before_it_connects(tmp_path):
    write_example(tmp_path)
    binary_picks(tmp_path)

    # connecting would fail with a psycopg error instead
    with pytest.raises(NotReady):
        load.load(UNREACHABLE, files(tmp_path))


# With a database


def test_the_database_gives_the_same_answers_as_the_files(database, tmp_path):
    write_example(tmp_path)
    expected = file_answers(tmp_path)

    assert load.load(database, files(tmp_path)) == (len(EXAMPLE) + 1, 1)  # plus the 2024 game

    assert answers() == expected
    explained = detail(EXPLAINED_ID)  # make sure there was something to compare
    assert explained["explanation"] and explained["factors"] and explained["stats"]


def test_a_season_with_no_finished_games_is_the_same_from_both(database, tmp_path):
    # no scores and no spreads, so those columns hold nothing at all
    write(tmp_path, [saved("2025_01_a", 1, "H", 0.6, None), saved("2025_01_b", 1, "A", 0.4, None)])
    expected = file_answers(tmp_path)

    load.load(database, files(tmp_path))

    assert answers() == expected
    assert expected["/api/v1/record"][0] == 200


def test_an_outdated_explanation_is_hidden_as_it_is_with_files(database, tmp_path):
    write_example(tmp_path, [with_numbers(home_win_probability=0.8)])

    load.load(database, files(tmp_path))

    assert detail(EXPLAINED_ID)["explanation"] is None


def test_loading_again_gives_the_same_answers(database, tmp_path):
    write_example(tmp_path)
    first = load.load(database, files(tmp_path))
    before = answers()

    assert load.load(database, files(tmp_path)) == first
    assert answers() == before


def test_loading_again_reflects_changed_files(database, tmp_path):
    write_example(tmp_path)
    load.load(database, files(tmp_path))
    before = answers()

    # a score arrives, one game is gone and the explanations file is deleted
    write(tmp_path, [with_numbers(home_score=20, away_score=10), *GAMES])
    (tmp_path / "picks" / "2025-explanations.json").unlink()
    load.load(database, files(tmp_path))

    assert answers() == file_answers(tmp_path)
    assert answers() != before
    assert detail(EXPLAINED_ID)["status"] == "final"


@pytest.mark.parametrize("damage", [no_picks, no_games_file, binary_picks, game_listed_twice])
def test_a_load_of_damaged_files_keeps_the_old_data(database, tmp_path, damage):
    write_example(tmp_path)
    load.load(database, files(tmp_path))
    before = answers()

    damage(tmp_path)
    with pytest.raises(NotReady):
        load.load(database, files(tmp_path))

    assert answers() == before


def test_a_failed_insert_keeps_the_old_data(database, tmp_path):
    write_example(tmp_path)
    load.load(database, files(tmp_path))
    before = answers()

    # each file passes its own checks, but the database allows a game ID only once
    path = tmp_path / "picks" / "2024.csv"
    repeated = pd.read_csv(tmp_path / "picks" / "2025.csv").head(1).assign(season=2024)
    pd.concat([pd.read_csv(path), repeated]).to_csv(path, index=False)
    with pytest.raises(psycopg.errors.UniqueViolation):
        load.load(database, files(tmp_path))

    assert answers() == before


def test_a_database_that_was_never_loaded_is_503(database):
    assert TestClient(app).get("/ready").status_code == 503


def test_games_are_served_if_only_the_explanations_cannot_be_read(database, tmp_path):
    write_example(tmp_path)
    load.load(database, files(tmp_path))
    with connect(database) as connection:
        connection.execute("DROP TABLE explanations")

    assert detail(EXPLAINED_ID)["explanation"] is None


def test_the_load_command_says_what_it_loaded(database, monkeypatch, capsys, tmp_path):
    write_example(tmp_path)
    monkeypatch.setattr(load, "Store", lambda: files(tmp_path))  # not the repository's picks

    load.main()

    assert capsys.readouterr().out == f"loaded {len(EXAMPLE) + 1} games and 1 explanations\n"


def test_loading_and_serving_use_no_other_network(database, monkeypatch, tmp_path):
    """Watches Python's own connections. The database driver connects outside Python."""
    local = {"127.0.0.1", "::1", "localhost"}
    real_connect, real_lookup = socket.socket.connect, socket.getaddrinfo

    def connect_locally(sock, address):
        assert address[0] in local, f"tried to connect to {address}"
        return real_connect(sock, address)

    def look_up_locally(host, *args, **kwargs):
        assert host in local, f"tried to look up {host}"
        return real_lookup(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect_locally)
    monkeypatch.setattr(socket, "getaddrinfo", look_up_locally)
    write_example(tmp_path)

    load.load(database, files(tmp_path))

    assert {status for status, _ in answers().values()} == {200, 404}
