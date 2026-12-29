"""Have Claude put each pick's factors into words.

Run (after python -m ml.predict):  python -m ml.explain

Claude only words numbers the model already produced; it never picks. Each explanation
is saved, so it is paid for once, and none is written after a game has kicked off.
A saved one is rewritten only if its facts change; delete its entry to force that.
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import anthropic
import pandas as pd
from dotenv import load_dotenv

from ml.features import ELO_HFA
from ml.record import saved_seasons

ROOT = Path(__file__).resolve().parents[1]  # the repository folder, where .env lives
MODEL = "claude-opus-5-6"

# how hard a push is, in log-odds. Anything under the last level is too small to mention
STRENGTHS = [(0.25, "strong"), (0.1, "moderate"), (0.05, "slight")]
# factors reworded or left out, so an explanation can't claim more than the model knows
WORDING = {"play efficiency": "play-by-play stats in the model", "neutral site": None}

TEAMS = {
    "ARI": "Arizona Cardinals",
    "ATL": "Atlanta Falcons",
    "BAL": "Baltimore Ravens",
    "BUF": "Buffalo Bills",
    "CAR": "Carolina Panthers",
    "CHI": "Chicago Bears",
    "CIN": "Cincinnati Bengals",
    "CLE": "Cleveland Browns",
    "DAL": "Dallas Cowboys",
    "DEN": "Denver Broncos",
    "DET": "Detroit Lions",
    "GB": "Green Bay Packers",
    "HOU": "Houston Texans",
    "IND": "Indianapolis Colts",
    "JAX": "Jacksonville Jaguars",
    "KC": "Kansas City Chiefs",
    "LA": "Los Angeles Rams",
    "LAC": "Los Angeles Chargers",
    "LV": "Las Vegas Raiders",
    "MIA": "Miami Dolphins",
    "MIN": "Minnesota Vikings",
    "NE": "New England Patriots",
    "NO": "New Orleans Saints",
    "NYG": "New York Giants",
    "NYJ": "New York Jets",
    "PHI": "Philadelphia Eagles",
    "PIT": "Pittsburgh Steelers",
    "SEA": "Seattle Seahawks",
    "SF": "San Francisco 49ers",
    "TB": "Tampa Bay Buccaneers",
    "TEN": "Tennessee Titans",
    "WAS": "Washington Commanders",
}

INSTRUCTIONS = """\
You explain an NFL prediction model's pick to a football fan reading a website.

Write 3 sentences of plain English, at most 75 words, with no headings, lists or markdown.
Make it concrete: back up the reasons with the most telling numbers. No wordplay.

The facts in the message are everything you know about this game:
- Use only those facts. Don't mention injuries, news, history or any player or number
  that isn't in them, even if you know it.
- The model has already made the pick. Explain it; don't question or change it.
- Give the chance exactly as written, and copy every other number exactly.
- "factors" are what pushed the model, strongest first. Build the explanation on the top
  ones. If an important one favors the other team, say so.
- "team numbers" are real figures to illustrate them. Pick two or three that matter; don't
  list them all. If a number cuts against a factor, don't hide that or explain it away.
- Elo is a team strength rating; higher is better. Playing at home adds the Elo points
  given, on top of the home team's rating.
- The quarterback rank is this model's own rating, not QBR or passer rating.
- Mention "play-by-play stats in the model" only if it is one of the main reasons for the
  pick: the strongest factor, or a strong or moderate one while others favor the opponent.
- Only call something an edge or a counterpunch if a listed factor favors that team. A
  team number with no factor behind it did not affect the pick.
- Quote points scored or allowed only if "recent scoring" is one of the factors.
- A rank is among the teams playing that week, so don't call a team the league's best
  unless the rank is out of 32.
- If the chance is below 55%, say the game is close to a toss-up.
- If a starting quarterback is a guess, say at least one starter is not confirmed,
  without saying which team's.
- At a neutral site, neither team is playing at home.
- No betting advice."""


def facts(pick):
    """Everything Claude is told about one pick, taken from its saved row."""
    chance = pick.home_win_probability
    if pick.pick != pick.home_team:
        chance = 1 - chance
    factors = []
    for factor in json.loads(pick.factors):
        name = WORDING.get(factor["factor"], factor["factor"])
        strength = next((word for level, word in STRENGTHS if factor["push"] >= level), None)
        if name and strength:
            factors.append(
                {"factor": name, "favors": TEAMS[factor["favors"]], "strength": strength}
            )
    # the factors say where the game is: "neutral site" takes the place of "home field"
    neutral = any(factor["factor"] == "neutral site" for factor in json.loads(pick.factors))
    joiner = "vs" if neutral else "at"
    stats = json.loads(pick.stats)
    return {
        "game": f"{TEAMS[pick.away_team]} {joiner} {TEAMS[pick.home_team]}",
        "played at a neutral site": neutral,
        "pick": TEAMS[pick.pick],
        "chance": f"{chance:.0%}",
        "a starting quarterback is a guess": bool(pick.qb_uncertain),
        "factors, strongest first": factors,
        "Elo points added for playing at home": 0 if neutral else ELO_HFA,
        "team numbers": {
            TEAMS[pick.home_team]: stats["home"],
            TEAMS[pick.away_team]: stats["away"],
        },
    }


def saved_pick(pick):
    """The parts of a saved row an explanation is about, exactly as they are in the file.

    Saved with each explanation, so the API can tell whether the pick has changed since,
    even after the wording in facts() does.
    """
    return {
        "pick": pick.pick,
        "home_win_probability": float(pick.home_win_probability),
        "qb_uncertain": bool(pick.qb_uncertain),
        "factors": pick.factors,
        "stats": pick.stats,
    }


def ask_claude(client, sent):
    """One paid request. Returns the text (None if it didn't finish) and the response."""
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,  # a ceiling, not a target; it includes Claude's thinking
        system=INSTRUCTIONS,
        messages=[{"role": "user", "content": json.dumps(sent, indent=2)}],
        output_config={"effort": "low"},  # a short rewording needs little thought
        # if the model declines, the API retries on another one that can answer
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    blocks = response.content
    # after a fallback, only what follows the last switch is the answer
    switches = [index for index, block in enumerate(blocks) if block.type == "fallback"]
    if switches:
        blocks = blocks[switches[-1] + 1 :]
    text = "".join(block.text for block in blocks if block.type == "text").strip()
    return (text if response.stop_reason == "end_turn" else None), response


def save(explanations, path):
    """Write a temporary file, then swap it in, so a crash can't lose paid answers."""
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(explanations, indent=2) + "\n", encoding="utf-8")
    part.replace(path)


def latest_week(picks_dir):
    """The season and the rows of the most recent week that has picks."""
    seasons = saved_seasons(picks_dir)
    if not seasons:
        raise SystemExit("no saved picks: run python -m ml.predict first")
    picks = pd.read_csv(Path(picks_dir) / f"{seasons[-1]}.csv")
    return seasons[-1], picks[picks.week == picks.week.max()]


def new_client():
    load_dotenv(ROOT / ".env")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("set ANTHROPIC_API_KEY in .env (see .env.example)")
    # a short timeout, so one slow request can't run on towards kickoff
    return anthropic.Anthropic(timeout=60)


def has_started(pick, now=None):
    return pd.Timestamp(pick.kickoff) <= (now or datetime.now(UTC))


def main(picks_dir=ROOT / "picks", client=None, now=None):
    season, picks = latest_week(picks_dir)
    path = Path(picks_dir) / f"{season}-explanations.json"
    explanations = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    written = reused = failed = input_tokens = output_tokens = 0

    for pick in picks.itertuples():
        saved_numbers = pd.notna(pick.factors) and pd.notna(getattr(pick, "stats", None))
        if has_started(pick, now) or not saved_numbers:
            continue
        sent = facts(pick)
        entry = explanations.get(pick.game_id, {})
        if entry.get("facts") == sent:
            if entry.get("saved_pick") != saved_pick(pick):  # changed too little to reword
                entry["saved_pick"] = saved_pick(pick)
                save(explanations, path)
            reused += 1
            continue
        if explanations.pop(pick.game_id, None):  # it describes an older version of the pick
            save(explanations, path)
        client = client or new_client()  # only needed once there is something to ask
        try:
            text, response = ask_claude(client, sent)
        except (  # worth skipping the game for; other errors, such as a bad key, stop the run
            anthropic.APIConnectionError,
            anthropic.RateLimitError,
            anthropic.InternalServerError,
        ) as error:
            print(f"{pick.game_id}: {error}")
            failed += 1
            continue
        input_tokens += response.usage.input_tokens
        output_tokens += response.usage.output_tokens
        if not text:
            print(f"{pick.game_id}: no complete answer ({response.stop_reason})")
            failed += 1
            continue
        if has_started(pick, now):  # it kicked off while we were waiting
            print(f"{pick.game_id}: kicked off before the answer arrived, not saved")
            failed += 1
            continue
        explanations[pick.game_id] = {
            "facts": sent,
            "saved_pick": saved_pick(pick),
            "text": text,
            "model": response.model,
            "written_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        save(explanations, path)
        written += 1
        print(f"{pick.game_id}: {text}")

    print(f"\nwrote {written}, reused {reused}, failed {failed}")
    print(f"tokens used: {input_tokens} in, {output_tokens} out")


if __name__ == "__main__":
    main()
