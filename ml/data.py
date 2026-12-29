"""Download NFLverse data and condense it into the tables the features need.

    data/games.csv            one row per game, with scores, starters and spread
    data/team_game_stats.csv  one row per team per game (offensive EPA, success rate...)
    data/qb_game_stats.csv    one row per quarterback per game (EPA on dropbacks)

Run:  python -m ml.data

The games file and the plays for the current and previous seasons are downloaded on
every run, so new results are picked up. Older seasons are downloaded once and reused
from data/pbp_cache/. The first run downloads about 500 MB.
"""

import socket
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

TIMEOUT = 60  # seconds without a response before a download gives up
FIRST_SEASON = 1999  # first season with play-by-play data
GAMES_URL = "https://github.com/nflverse/nfldata/raw/master/data/games.csv"
PLAYS_URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{}.csv.gz"
COLUMNS = [
    "game_id",
    "posteam",
    "pass",
    "rush",
    "epa",
    "success",
    "qb_dropback",
    "qb_epa",
    "id",
    "interception",
    "fumble_lost",
]


def download(url, path):
    """Download to a temporary file first, so a failed download can't leave half a file."""
    part = path.with_name(path.name + ".part")
    urllib.request.urlretrieve(url, part)
    part.replace(path)


def latest_season(games_file):
    """The newest season with at least one finished game."""
    games = pd.read_csv(games_file, usecols=["season", "home_score"])
    return int(games[games.home_score.notna()].season.max())


def download_games(data_dir):
    """Fetch the games file (schedule, scores, starters and spread). Returns its path."""
    # without this, a stalled connection would hang the program forever
    socket.setdefaulttimeout(TIMEOUT)
    path = Path(data_dir) / "games.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    download(GAMES_URL, path)
    return path


def download_all(data_dir):
    """Fetch the games file and each season's plays. Returns the play file paths."""
    data_dir = Path(data_dir)
    cache = data_dir / "pbp_cache"
    cache.mkdir(parents=True, exist_ok=True)
    games_file = download_games(data_dir)

    current = latest_season(games_file)
    paths = []
    for season in range(FIRST_SEASON, current + 1):
        path = cache / f"play_by_play_{season}.csv.gz"
        # last season too: our copy may predate its final weeks and playoffs
        if season >= current - 1 or not path.exists():
            print(f"downloading {season}", flush=True)
            try:
                download(PLAYS_URL.format(season), path)
            except urllib.error.HTTPError as error:
                # a new season's plays can appear a little after its first scores
                if error.code != 404 or season != current:
                    raise
                print(f"WARNING: {season} play-by-play is not published yet")
        if path.exists():
            paths.append(path)
    return paths


def real_plays(plays):
    """Keep pass and run plays that have a team and an EPA value."""
    pass_or_run = (plays["pass"] == 1) | (plays["rush"] == 1)
    complete = plays.epa.notna() & plays.posteam.notna()
    return plays[pass_or_run & complete]


def summarize(plays):
    """Turn a table of plays into per-team and per-quarterback game totals."""
    plays = plays.copy()
    plays["turnover"] = plays.interception.fillna(0) + plays.fumble_lost.fillna(0)
    plays["pass_epa"] = plays.epa.where(plays["pass"] == 1)
    plays["rush_epa"] = plays.epa.where(plays["rush"] == 1)

    teams = plays.groupby(["game_id", "posteam"], as_index=False).agg(
        plays=("epa", "size"),
        epa=("epa", "mean"),
        success=("success", "mean"),
        pass_epa=("pass_epa", "mean"),
        rush_epa=("rush_epa", "mean"),
        turnovers=("turnover", "sum"),
    )
    dropbacks = plays[(plays.qb_dropback == 1) & plays.id.notna()]
    qbs = dropbacks.groupby(["game_id", "id"], as_index=False).agg(
        dropbacks=("qb_epa", "size"), qb_epa_sum=("qb_epa", "sum")
    )
    return teams.rename(columns={"posteam": "team"}), qbs.rename(columns={"id": "qb_id"})


def condense(paths, data_dir):
    """Summarize each season's plays and write the two stats files."""
    teams, qbs = [], []
    for path in paths:
        # read in chunks and filter as we go, so memory use stays small
        chunks = pd.read_csv(path, usecols=COLUMNS, chunksize=5000)
        season_teams, season_qbs = summarize(pd.concat(real_plays(chunk) for chunk in chunks))
        teams.append(season_teams)
        qbs.append(season_qbs)
    pd.concat(teams).to_csv(Path(data_dir) / "team_game_stats.csv", index=False)
    pd.concat(qbs).to_csv(Path(data_dir) / "qb_game_stats.csv", index=False)


def main(data_dir="data"):
    condense(download_all(data_dir), data_dir)
    print(f"data is ready in {data_dir}/")


if __name__ == "__main__":
    main()
