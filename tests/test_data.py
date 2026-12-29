"""Tests for ml.data. Nothing here touches the network."""

import socket
import urllib.error

import pandas as pd
import pytest

from ml import data


def play(**changes):
    """One made-up pass play; pass keyword arguments to change any column."""
    row = {
        "game_id": "g0",
        "posteam": "KC",
        "pass": 1,
        "rush": 0,
        "epa": 0.5,
        "success": 1,
        "qb_dropback": 1,
        "qb_epa": 0.5,
        "id": "qb1",
        "interception": 0,
        "fumble_lost": 0,
    }
    return {**row, **changes}


def test_only_complete_pass_and_run_plays_are_kept():
    plays = pd.DataFrame(
        [
            play(game_id="pass"),
            play(game_id="run", **{"pass": 0, "rush": 1}),
            play(game_id="kickoff", **{"pass": 0}),
            play(game_id="no epa", epa=None),
            play(game_id="no team", posteam=None),
        ]
    )

    assert list(data.real_plays(plays).game_id) == ["pass", "run"]


def test_plays_are_summarized_per_team_and_per_quarterback():
    plays = pd.DataFrame(
        [
            play(epa=1.0, qb_epa=1.0),
            play(epa=-0.5, qb_epa=-0.5, success=0, interception=1),
            play(epa=0.1, id="rb1", qb_dropback=0, **{"pass": 0, "rush": 1}),
        ]
    )

    teams, qbs = data.summarize(plays)

    team = teams.iloc[0]
    assert (team.team, team.plays, team.turnovers) == ("KC", 3, 1)
    assert team.epa == pytest.approx(0.2)
    assert team.pass_epa == pytest.approx(0.25)
    assert team.rush_epa == pytest.approx(0.1)
    # the run is not a dropback, so it doesn't count toward any quarterback
    assert list(qbs.qb_id) == ["qb1"]
    assert (qbs.dropbacks[0], qbs.qb_epa_sum[0]) == (2, 0.5)


def test_current_and_previous_seasons_are_downloaded_again(tmp_path, monkeypatch):
    fetched = []
    games = "season,home_score\n1999,10\n2000,3\n2001,7\n2002,\n"

    def fake_download(url, path):
        fetched.append(path.name)
        path.write_text(games)

    monkeypatch.setattr(data, "download", fake_download)

    # first run: every season with a finished game (2002 has not started)
    data.download_all(tmp_path)
    assert fetched == ["games.csv"] + [f"play_by_play_{y}.csv.gz" for y in (1999, 2000, 2001)]

    # next run: 1999 is already cached, so it is left alone
    fetched.clear()
    data.download_all(tmp_path)
    assert fetched == ["games.csv"] + [f"play_by_play_{y}.csv.gz" for y in (2000, 2001)]

    # 2002 gets its first finished game, so 2000 is no longer re-fetched
    games = games.replace("2002,", "2002,14")
    fetched.clear()
    paths = data.download_all(tmp_path)
    assert fetched == ["games.csv"] + [f"play_by_play_{y}.csv.gz" for y in (2001, 2002)]
    assert [path.name for path in paths] == [
        f"play_by_play_{y}.csv.gz" for y in (1999, 2000, 2001, 2002)
    ]


def fail_plays_download(monkeypatch, season, code):
    """Fake downloads of seasons 1999-2001, with one season's plays failing."""

    def fake_download(url, path):
        if path.name == f"play_by_play_{season}.csv.gz":
            raise urllib.error.HTTPError(url, code, "failed", None, None)
        path.write_text("season,home_score\n1999,10\n2000,3\n2001,7\n")

    monkeypatch.setattr(data, "download", fake_download)


def test_unpublished_current_season_is_skipped_with_a_warning(tmp_path, monkeypatch, capsys):
    fail_plays_download(monkeypatch, 2001, 404)

    paths = data.download_all(tmp_path)

    assert [path.name for path in paths] == [f"play_by_play_{y}.csv.gz" for y in (1999, 2000)]
    assert "WARNING: 2001 play-by-play is not published yet" in capsys.readouterr().out


def test_a_404_keeps_the_current_seasons_cached_copy(tmp_path, monkeypatch):
    cached = tmp_path / "pbp_cache" / "play_by_play_2001.csv.gz"
    cached.parent.mkdir()
    cached.write_text("cached plays")
    fail_plays_download(monkeypatch, 2001, 404)

    paths = data.download_all(tmp_path)

    assert cached in paths
    assert cached.read_text() == "cached plays"


@pytest.mark.parametrize("season, code", [(2000, 404), (1999, 404), (2001, 500)])
def test_other_download_errors_are_raised(tmp_path, monkeypatch, season, code):
    fail_plays_download(monkeypatch, season, code)

    with pytest.raises(urllib.error.HTTPError) as error:
        data.download_all(tmp_path)

    assert error.value.code == code


def test_condense_writes_the_two_stats_files_for_all_seasons(tmp_path):
    paths = []
    for game_id in ["g2023", "g2024"]:
        path = tmp_path / f"{game_id}.csv.gz"
        # the real files have many more columns than we read
        pd.DataFrame([play(game_id=game_id, unused="x")]).to_csv(path, index=False)
        paths.append(path)

    data.condense(paths, tmp_path)

    teams = pd.read_csv(tmp_path / "team_game_stats.csv")
    qbs = pd.read_csv(tmp_path / "qb_game_stats.csv")
    assert list(teams.columns) == [
        "game_id",
        "team",
        "plays",
        "epa",
        "success",
        "pass_epa",
        "rush_epa",
        "turnovers",
    ]
    assert list(qbs.columns) == ["game_id", "qb_id", "dropbacks", "qb_epa_sum"]
    assert list(teams.game_id) == ["g2023", "g2024"]
    assert list(qbs.game_id) == ["g2023", "g2024"]


def test_a_successful_download_replaces_the_old_file(tmp_path, monkeypatch):
    def fake_urlretrieve(url, path):
        path.write_text("new contents")

    monkeypatch.setattr(data.urllib.request, "urlretrieve", fake_urlretrieve)
    target = tmp_path / "games.csv"
    target.write_text("old contents")

    data.download("https://example.invalid/games.csv", target)

    assert target.read_text() == "new contents"
    assert list(tmp_path.iterdir()) == [target]  # no temporary file left behind


def test_a_failed_download_keeps_the_old_file(tmp_path, monkeypatch):
    def broken_download(url, path):
        path.write_text("half a fi")
        raise OSError("connection lost")

    monkeypatch.setattr(data.urllib.request, "urlretrieve", broken_download)
    target = tmp_path / "games.csv"
    target.write_text("old contents")

    with pytest.raises(OSError):
        data.download("https://example.invalid/games.csv", target)

    assert target.read_text() == "old contents"


def test_downloads_have_a_time_limit(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(
        data, "download_all", lambda folder: seen.append(socket.getdefaulttimeout())
    )
    monkeypatch.setattr(data, "condense", lambda paths, folder: None)
    previous = socket.getdefaulttimeout()

    try:
        data.main(tmp_path)
    finally:
        socket.setdefaulttimeout(previous)

    assert seen == [data.TIMEOUT]
