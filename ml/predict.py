"""Pick the winners of the next week's games and save the picks.

Run:  python -m ml.predict

A pick can change until two hours before its game's kickoff. After kickoff it is locked:
the saved row is never added or changed, so the file is an honest record.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import joblib
import pandas as pd

from ml import data
from ml.factors import pick_factors
from ml.features import EXTENDED, build_dataset
from ml.record import vegas_pick
from ml.stats import pick_stats
from ml.train import train

EASTERN = ZoneInfo("America/New_York")  # NFLverse lists kickoff times in Eastern
# no picks for games further off than this: the schedule is out months early, and the
# Super Bowl is two weeks after the games before it
MOST_DAYS_AHEAD = 15
# a pick is final this long before kickoff, so it can't reach the site after the game starts
FINAL_BEFORE = timedelta(hours=2)


def kickoff_times(games):
    """When each game starts, as timezone-aware times."""
    times = pd.to_datetime(games.gameday.astype(str).str[:10] + " " + games.gametime)
    return times.dt.tz_localize(EASTERN)


def next_week(games, now):
    """The (season, week) of the earliest game that has not kicked off, or None."""
    waiting = games[games.home_score.isna() & (kickoff_times(games) > now)]
    if waiting.empty:
        return None
    first = waiting.sort_values(["gameday", "gametime"]).iloc[0]
    return int(first.season), int(first.week)


def missing_stats(games, data_dir, season):
    """Finished games this season whose play-by-play has not arrived yet."""
    finished = set(games[(games.season == season) & games.home_score.notna()].game_id)
    teams, qbs = [
        set(pd.read_csv(Path(data_dir) / name, usecols=["game_id"]).game_id)
        for name in ["team_game_stats.csv", "qb_game_stats.csv"]
    ]
    return sorted(finished - (teams & qbs))


def season_model(dataset, season, models_dir):
    """This season's model: trained once on all earlier seasons, then reused."""
    path = Path(models_dir) / f"season_{season}.joblib"
    if path.exists():
        return joblib.load(path)
    earlier = dataset[dataset.season < season]
    model = train(earlier.assign(home_win=earlier.home_win.astype(int)))
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)
    print(f"trained the {season} model on {len(earlier)} earlier games")
    return model


def make_picks(model, games, now):
    """One row per game: who we pick and how likely the home team is to win."""
    probability = model.predict_proba(games[EXTENDED])[:, 1]
    home = probability > 0.5
    return pd.DataFrame(
        {
            "season": games.season,
            "week": games.week,
            "game_id": games.game_id,
            "kickoff": [time.isoformat() for time in kickoff_times(games)],
            "away_team": games.away_team,
            "home_team": games.home_team,
            "pick": games.home_team.where(home, games.away_team),
            "home_win_probability": probability.round(3),
            "away_qb_id": games.away_qb_id,
            "home_qb_id": games.home_qb_id,
            "qb_uncertain": games.qb_uncertain,
            "spread_line": games.spread_line,  # recorded for later; not a model input
            "made_at": now.isoformat(timespec="seconds"),
            "factors": [json.dumps(factors) for factors in pick_factors(model, games)],
        }
    )


def save_picks(picks, path, now):
    """Save the new picks, replacing earlier ones for games that have not started.

    A saved pick is locked once its saved kickoff passes, even if the schedule later
    lists a later time. Returns the picks that were saved.
    """
    path = Path(path)
    saved = picks
    if path.exists():
        old = pd.read_csv(path)
        locked = old[pd.to_datetime(old.kickoff, utc=True) <= now]
        saved = picks[~picks.game_id.isin(locked.game_id)]
        picks = pd.concat([old[~old.game_id.isin(saved.game_id)], saved])
    path.parent.mkdir(parents=True, exist_ok=True)
    # write a temporary file, then swap it in, so a crash can't destroy the record
    part = path.with_name(path.name + ".part")
    picks.sort_values(["kickoff", "game_id"]).to_csv(part, index=False)
    part.replace(path)
    return saved


def show(picks):
    picks = picks.assign(vegas=vegas_pick(picks)).sort_values(["kickoff", "game_id"])
    for pick in picks.itertuples():
        chance = pick.home_win_probability
        confidence = chance if pick.pick == pick.home_team else 1 - chance
        when = datetime.fromisoformat(pick.kickoff).strftime("%a %b %d %I:%M %p")
        note = "  (quarterback is a guess)" if pick.qb_uncertain else ""
        if pd.notna(pick.vegas) and pick.vegas != pick.pick:
            note = f"  << Vegas favors {pick.vegas}{note}"
        matchup = f"{pick.away_team:>3} at {pick.home_team:<3}"
        print(f"{when} ET  {matchup}  pick {pick.pick:<3} {confidence:.0%}{note}")


def main(data_dir="data", models_dir="models", picks_dir="picks", now=None, download=True):
    if download:
        data.main(data_dir)
    started = now or datetime.now(EASTERN)
    games = pd.read_csv(Path(data_dir) / "games.csv")
    upcoming = next_week(games, started)
    if upcoming is None:
        print("no upcoming games are listed")
        return
    season, week = upcoming
    waiting = games[(games.season == season) & (games.week == week) & games.home_score.isna()]
    times = kickoff_times(waiting)
    first = times[times > started].min()
    if first - started > timedelta(days=MOST_DAYS_AHEAD):
        print(f"the next game is on {first:%B %d, %Y}. It is too early to pick it.")
        return
    unscored = (games.season == season) & (games.week < week) & games.home_score.isna()
    if unscored.any():  # for example, while Monday night's game is being played
        ids = ", ".join(games[unscored].game_id)
        print(f"waiting on final scores for {ids}. Run again later.")
        return

    missing = missing_stats(games, data_dir, season)
    if missing:
        print(f"WARNING: no play-by-play yet for {', '.join(missing)}.")
        print("These picks leave those games out of recent form. Run again later.")

    dataset = build_dataset(data_dir, upcoming=upcoming)
    model = season_model(dataset, season, models_dir)
    now = now or datetime.now(EASTERN)  # read again: building and training take time
    in_week = dataset[(dataset.season == season) & (dataset.week == week)]
    open_games = in_week[in_week.home_score.isna() & (kickoff_times(in_week) > now + FINAL_BEFORE)]
    if open_games.empty:  # the last one kicked off while we were working
        print("every game this week has started or is about to. No picks were changed.")
        return
    picks = make_picks(model, open_games, now)
    picks["stats"] = picks.game_id.map(pick_stats(dataset, season, week))

    path = Path(picks_dir) / f"{season}.csv"
    picks = save_picks(picks, path, now)
    print(f"\n{season} week {week}: {len(picks)} games")
    show(picks)
    print(f"\nsaved to {path}")


if __name__ == "__main__":
    main()
