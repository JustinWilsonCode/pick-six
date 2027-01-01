"""Tests for ml.explain, with a fake Claude client. No network, no API key, no .env."""

import json
from datetime import datetime
from types import SimpleNamespace

import anthropic
import httpx2
import pandas as pd
import pytest

from ml import explain
from ml.features import ELO_HFA

NOW = datetime.fromisoformat("2025-09-07T12:00:00-04:00")
BEFORE_NOW = "2025-09-04T20:00:00-04:00"
AFTER_NOW = "2025-09-07T13:00:00-04:00"


@pytest.fixture(autouse=True)
def no_real_key_or_client(monkeypatch):
    """Never read .env or make a real client, even if a test goes wrong."""

    def fail(*args, **kwargs):
        raise AssertionError("tried to make a real client")

    monkeypatch.setattr(explain, "load_dotenv", lambda path: None)
    monkeypatch.setattr(explain.anthropic, "Anthropic", fail)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def factor(name, favors="KC", push=0.3):
    return {"factor": name, "favors": favors, "push": push}


def numbers(**home_changes):
    """Both teams' saved numbers, as the JSON in the stats column."""
    home = {"record": "1-0", "elo_rating": 1550} | home_changes
    return json.dumps({"home": home, "away": {"record": "0-1", "elo_rating": 1450}})


def row(game_id="g1", **changes):
    """One made-up saved pick: KC at home against DAL."""
    pick = {
        "game_id": game_id,
        "week": 1,
        "kickoff": AFTER_NOW,
        "home_team": "KC",
        "away_team": "DAL",
        "pick": "KC",
        "home_win_probability": 0.7,
        "spread_line": -3.5,
        "qb_uncertain": False,
        "factors": json.dumps([factor("team rating")]),
        "stats": numbers(),
    }
    return pick | changes


def facts(**changes):
    return explain.facts(SimpleNamespace(**row(**changes)))


def answer(text="KC is favored.", stop_reason="end_turn"):
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking"),
            SimpleNamespace(type="text", text=text),
        ],
        stop_reason=stop_reason,
        model="fake-model",
        usage=SimpleNamespace(input_tokens=100, output_tokens=20),
    )


class FakeClient:
    """Gives the listed answers in order (an exception is raised) and keeps each request."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []
        self.beta = SimpleNamespace(messages=self)

    def create(self, **request):
        self.requests.append(request)
        result = self.answers.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def api_error(kind, status):
    request = httpx2.Request("POST", "https://example.invalid")
    return kind("made-up error", response=httpx2.Response(status, request=request), body=None)


def save_picks(folder, *rows, season=2025):
    pd.DataFrame(rows).to_csv(folder / f"{season}.csv", index=False)


def saved(folder):
    return json.loads((folder / "2025-explanations.json").read_text(encoding="utf-8"))


def run(folder, *answers):
    client = FakeClient(*answers)
    explain.main(picks_dir=folder, client=client, now=NOW)
    return client


def reports_missing(count):
    """Expect main() to fail the run because this many explanations are missing."""
    return pytest.raises(SystemExit, match=f"^{count} explanations are missing")


# facts()


@pytest.mark.parametrize("pick, chance", [("KC", "70%"), ("DAL", "30%")])
def test_chance_is_for_the_picked_team(pick, chance):
    assert facts(pick=pick)["chance"] == chance


@pytest.mark.parametrize(
    "push, strength",
    [(0.25, "strong"), (0.24, "moderate"), (0.1, "moderate"), (0.09, "slight"), (0.05, "slight")],
)
def test_push_is_put_into_words(push, strength):
    told = facts(factors=json.dumps([factor("rest", "DAL", push)]))

    assert told["factors, strongest first"] == [
        {"factor": "rest", "favors": "Dallas Cowboys", "strength": strength}
    ]


def test_small_and_neutral_site_factors_are_left_out():
    listed = [factor("neutral site", push=0.9), factor("team rating"), factor("rest", push=0.049)]

    told = facts(factors=json.dumps(listed))

    assert [f["factor"] for f in told["factors, strongest first"]] == ["team rating"]


def test_play_efficiency_is_renamed():
    told = facts(factors=json.dumps([factor("play efficiency")]))

    assert told["factors, strongest first"][0]["factor"] == "play-by-play stats in the model"


def test_team_numbers_are_sent_under_each_teams_name():
    assert facts()["team numbers"] == {
        "Kansas City Chiefs": {"record": "1-0", "elo_rating": 1550},
        "Dallas Cowboys": {"record": "0-1", "elo_rating": 1450},
    }


@pytest.mark.parametrize(
    "venue, joiner, neutral, elo_points",
    [("neutral site", "vs", True, 0), ("home field", "at", False, ELO_HFA)],
)
def test_a_neutral_site_game_says_so(venue, joiner, neutral, elo_points):
    told = facts(factors=json.dumps([factor(venue)]))

    assert told["game"] == f"Dallas Cowboys {joiner} Kansas City Chiefs"
    assert told["played at a neutral site"] is neutral
    assert told["Elo points added for playing at home"] == elo_points


def test_the_spread_is_not_sent(tmp_path):
    save_picks(tmp_path, row(spread_line=-13.5))

    client = run(tmp_path, answer())

    sent = client.requests[0]["messages"][0]["content"]
    assert "13.5" not in sent
    assert "spread" not in sent.lower()
    assert "vegas" not in sent.lower()
    assert json.loads(sent) == facts()


# main()


def test_an_answer_is_saved_with_its_facts_and_model(tmp_path, capsys):
    save_picks(tmp_path, row())

    run(tmp_path, answer("KC is favored."))

    entry = saved(tmp_path)["g1"]
    assert (entry["text"], entry["model"], entry["facts"]) == (
        "KC is favored.",
        "fake-model",
        facts(),
    )
    assert "tokens used: 100 in, 20 out" in capsys.readouterr().out


def test_only_the_latest_week_of_the_latest_season_is_explained(tmp_path):
    save_picks(tmp_path, row("last-season", week=9), season=2024)
    save_picks(tmp_path, row("week1", week=1), row("week2", week=2))

    run(tmp_path, answer())

    assert list(saved(tmp_path)) == ["week2"]
    assert not (tmp_path / "2024-explanations.json").exists()


def test_started_games_and_rows_without_saved_numbers_are_skipped(tmp_path):
    save_picks(
        tmp_path,
        row("started", kickoff=BEFORE_NOW),
        row("kicking-off", kickoff=NOW.isoformat()),
        row("no-factors", factors=None),
        row("no-stats", stats=None),
        row("open"),
    )

    client = run(tmp_path, answer())

    assert len(client.requests) == 1
    assert list(saved(tmp_path)) == ["open"]


def test_a_picks_file_from_before_stats_were_saved_is_skipped(tmp_path):
    old = row()
    del old["stats"]
    save_picks(tmp_path, old)

    client = run(tmp_path)

    assert client.requests == []


def test_an_explanation_is_rewritten_when_a_team_number_changes(tmp_path):
    save_picks(tmp_path, row())
    run(tmp_path, answer("First."))
    save_picks(tmp_path, row(stats=numbers(record="2-0")))

    run(tmp_path, answer("Second."))

    assert saved(tmp_path)["g1"]["text"] == "Second."


def test_without_a_given_time_the_current_time_is_used(tmp_path):
    save_picks(
        tmp_path,
        row("past", kickoff="2000-01-01T13:00:00-05:00"),
        row("future", kickoff="2099-01-01T13:00:00-05:00"),
    )

    explain.main(picks_dir=tmp_path, client=FakeClient(answer()))

    assert list(saved(tmp_path)) == ["future"]


def test_a_saved_explanation_is_reused(tmp_path, capsys):
    save_picks(tmp_path, row())
    run(tmp_path, answer("First."))

    client = run(tmp_path)

    assert client.requests == []
    assert saved(tmp_path)["g1"]["text"] == "First."
    assert "wrote 0, reused 1, failed 0" in capsys.readouterr().out


def test_the_saved_pick_is_kept_exactly_as_in_the_picks_file(tmp_path):
    save_picks(tmp_path, row())

    run(tmp_path, answer())

    assert saved(tmp_path)["g1"]["saved_pick"] == {
        "pick": "KC",
        "home_win_probability": 0.7,
        "qb_uncertain": False,
        "factors": row()["factors"],
        "stats": row()["stats"],
    }


@pytest.mark.parametrize(
    "change",
    [
        {"home_win_probability": 0.7001},
        {"factors": json.dumps([factor("team rating", push=0.31)])},
    ],
)
def test_reuse_refreshes_the_saved_pick_without_asking_claude(tmp_path, monkeypatch, change):
    save_picks(tmp_path, row())
    run(tmp_path, answer("First."))
    before = saved(tmp_path)["g1"]
    save_picks(tmp_path, row(**change))  # too small a change to alter the facts
    monkeypatch.setattr(explain, "new_client", lambda: pytest.fail("made a client"))

    explain.main(picks_dir=tmp_path, now=NOW)

    after = saved(tmp_path)["g1"]
    assert after == before | {"saved_pick": before["saved_pick"] | change}


def test_reuse_adds_the_saved_pick_to_an_entry_without_one(tmp_path):
    save_picks(tmp_path, row())
    old = {"g1": {"facts": facts(), "text": "First."}}
    (tmp_path / "2025-explanations.json").write_text(json.dumps(old), encoding="utf-8")

    client = run(tmp_path)

    assert client.requests == []
    assert saved(tmp_path)["g1"]["saved_pick"]["factors"] == row()["factors"]


def test_an_explanation_is_rewritten_when_the_facts_change(tmp_path):
    save_picks(tmp_path, row())
    run(tmp_path, answer("First."))
    save_picks(tmp_path, row(home_win_probability=0.8))

    run(tmp_path, answer("Second."))

    assert saved(tmp_path)["g1"]["text"] == "Second."
    assert saved(tmp_path)["g1"]["facts"]["chance"] == "80%"


@pytest.mark.parametrize(
    "failure",
    [api_error(anthropic.InternalServerError, 500), answer(stop_reason="max_tokens")],
)
def test_an_outdated_explanation_is_removed_if_the_rewrite_fails(tmp_path, failure):
    save_picks(tmp_path, row("g1"), row("g2"))
    run(tmp_path, answer(), answer())
    save_picks(tmp_path, row("g1", home_win_probability=0.8), row("g2"))

    with reports_missing(1):
        run(tmp_path, failure)

    assert list(saved(tmp_path)) == ["g2"]


def test_an_answer_that_arrives_after_kickoff_is_not_saved(tmp_path, monkeypatch, capsys):
    clock = SimpleNamespace(time=NOW)
    monkeypatch.setattr(explain, "datetime", SimpleNamespace(now=lambda zone: clock.time))

    class SlowClient(FakeClient):
        def create(self, **request):
            clock.time = datetime.fromisoformat(AFTER_NOW)  # kickoff passes while waiting
            return super().create(**request)

    save_picks(tmp_path, row())

    with reports_missing(1):
        explain.main(picks_dir=tmp_path, client=SlowClient(answer()))

    assert not (tmp_path / "2025-explanations.json").exists()
    assert "wrote 0, reused 0, failed 1" in capsys.readouterr().out


def test_after_a_fallback_only_the_text_after_the_last_switch_is_kept():
    response = answer()
    response.content = [
        SimpleNamespace(type="text", text="First try. "),
        SimpleNamespace(type="fallback"),
        SimpleNamespace(type="text", text="Second try. "),
        SimpleNamespace(type="fallback"),
        SimpleNamespace(type="text", text="KC is favored."),
    ]

    text, _ = explain.ask_claude(FakeClient(response), {})

    assert text == "KC is favored."


@pytest.mark.parametrize(
    "unfinished",
    [answer(stop_reason="max_tokens"), answer(stop_reason="refusal"), answer(text="  ")],
)
def test_an_unfinished_answer_is_not_saved(tmp_path, capsys, unfinished):
    save_picks(tmp_path, row("g1"), row("g2"))

    with reports_missing(1):
        run(tmp_path, unfinished, answer())

    assert list(saved(tmp_path)) == ["g2"]
    out = capsys.readouterr().out
    assert "wrote 1, reused 0, failed 1" in out
    assert "tokens used: 200 in, 40 out" in out  # an unfinished answer is still paid for


@pytest.mark.parametrize(
    "error",
    [
        anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid")),
        api_error(anthropic.RateLimitError, 429),
        api_error(anthropic.InternalServerError, 500),
        api_error(anthropic.OverloadedError, 529),
    ],
)
def test_a_temporary_error_skips_that_game_only(tmp_path, capsys, error):
    save_picks(tmp_path, row("g1"), row("g2"))

    with reports_missing(1):
        run(tmp_path, error, answer())

    assert list(saved(tmp_path)) == ["g2"]
    assert "wrote 1, reused 0, failed 1" in capsys.readouterr().out


def test_the_run_fails_after_the_summary_and_keeps_what_it_did(tmp_path, capsys):
    save_picks(tmp_path, row("g1"))
    run(tmp_path, answer("Earlier."))
    save_picks(tmp_path, row("g1"), row("g2"), row("g3"), row("g4"))
    error = api_error(anthropic.InternalServerError, 500)
    capsys.readouterr()

    with reports_missing(2):
        run(tmp_path, error, answer("Third."), answer(stop_reason="max_tokens"))

    texts = {game_id: entry["text"] for game_id, entry in saved(tmp_path).items()}
    assert texts == {"g1": "Earlier.", "g3": "Third."}
    out = capsys.readouterr().out
    assert "wrote 1, reused 1, failed 2" in out
    assert "tokens used: 200 in, 40 out" in out


def test_a_bad_key_stops_the_run_and_keeps_earlier_answers(tmp_path):
    save_picks(tmp_path, row("g1"), row("g2"), row("g3"))
    client = FakeClient(answer(), api_error(anthropic.AuthenticationError, 401), answer())

    with pytest.raises(anthropic.AuthenticationError):
        explain.main(picks_dir=tmp_path, client=client, now=NOW)

    assert len(client.requests) == 2  # g3 was never asked
    assert list(saved(tmp_path)) == ["g1"]


def test_no_client_is_made_when_there_is_nothing_to_ask(tmp_path, monkeypatch):
    save_picks(tmp_path, row(kickoff=BEFORE_NOW))
    monkeypatch.setattr(explain, "new_client", lambda: pytest.fail("made a client"))

    explain.main(picks_dir=tmp_path, now=NOW)

    assert not (tmp_path / "2025-explanations.json").exists()


def test_one_client_is_made_for_all_the_games(tmp_path, monkeypatch):
    save_picks(tmp_path, row("g1"), row("g2"))
    clients = [FakeClient(answer(), answer())]
    monkeypatch.setattr(explain, "new_client", clients.pop)

    explain.main(picks_dir=tmp_path, now=NOW)

    assert list(saved(tmp_path)) == ["g1", "g2"]


def test_a_missing_key_exits_with_a_message(tmp_path):
    save_picks(tmp_path, row())

    with pytest.raises(SystemExit, match="set ANTHROPIC_API_KEY"):
        explain.main(picks_dir=tmp_path, now=NOW)


def test_the_client_gives_up_after_60_seconds(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "made-up-key")
    monkeypatch.setattr(explain.anthropic, "Anthropic", lambda **options: options)

    assert explain.new_client() == {"timeout": 60}


def test_no_saved_picks_exits_with_a_message(tmp_path):
    with pytest.raises(SystemExit, match="no saved picks"):
        explain.main(picks_dir=tmp_path)
