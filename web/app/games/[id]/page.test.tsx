import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import GamePage from "@/app/games/[id]/page";
import type { GameDetail, TeamStats } from "@/lib/api";

const getApi = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ getApi }));
afterEach(() => getApi.mockReset());

const TEAM: TeamStats = {
  record: "10-5",
  elo_rating: 1567,
  elo_rank: "11th of 32",
  points_per_game_last_5: 24,
  points_allowed_per_game_last_5: 24.8,
  quarterback: "Joe Burrow",
  quarterback_rank: "5th of 32",
};

const GAME: GameDetail = {
  game_id: "2026_17_BAL_CIN",
  season: 2026,
  week: 17,
  kickoff: "2026-12-31T20:15:00-05:00",
  away_team: "BAL",
  home_team: "CIN",
  away_team_name: "Baltimore Ravens",
  home_team_name: "Cincinnati Bengals",
  pick: "CIN",
  confidence: 0.707,
  home_win_probability: 0.707,
  vegas_pick: "CIN",
  disagreement: false,
  status: "pending",
  away_score: null,
  home_score: null,
  winner: null,
  model_correct: null,
  vegas_correct: null,
  spread_line: 10.5,
  qb_uncertain: false,
  made_at: "2026-12-29T17:23:19-05:00",
  explanation: "The Bengals are the stronger team.",
  factors: [{ factor: "team rating", favors: "CIN", push: 0.331 }],
  stats: { home: TEAM, away: { ...TEAM, record: "5-9-1", quarterback: null } },
};

/** The page for this game, as plain text. */
async function page(game: GameDetail | null) {
  getApi.mockResolvedValueOnce(game);
  const element = await GamePage({
    params: Promise.resolve({ id: "2026_17_BAL_CIN" }),
    searchParams: Promise.resolve({}),
  });
  const html = renderToStaticMarkup(element);
  return html.replace(/<!-- -->/g, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
}

describe("GamePage", () => {
  it("shows the pick, its explanation, factors and both teams", async () => {
    const shown = await page(GAME);

    expect(getApi).toHaveBeenCalledWith("/api/v1/games/2026_17_BAL_CIN");
    expect(shown).toContain("Ravens 29%");
    expect(shown).toContain("Bengals 71%");
    expect(shown).toContain("Vegas: Bengals by 10.5");
    expect(shown).toContain("Pick made Tuesday, Dec 29");
    expect(shown).toContain("The Bengals are the stronger team.");
    expect(shown).toContain("Team Rating · strong, favors Bengals");
    expect(shown).toContain("5-9-1 Record 10-5");
    expect(shown).toContain("Not confirmed Quarterback Joe Burrow");
    expect(shown).not.toMatch(/guessed|Final|Differs/);
  });

  it("links back to a playoff round by its name", async () => {
    const shown = await page({ ...GAME, week: 19 });

    expect(shown).toContain("← Wild Card");
    expect(shown).not.toContain("Week 19");
  });

  it("shows a final score and whether the model was right", async () => {
    const shown = await page({
      ...GAME,
      status: "final",
      away_score: 17,
      home_score: 24,
      model_correct: true,
    });

    expect(shown).toContain("Final · Thursday, Dec 31");
    expect(shown).toContain("Bengals 24");
    expect(shown).toContain("The model had Bengals at 71% ✓ Correct");
  });

  it("flags a disagreement, an away favorite and a guessed quarterback", async () => {
    const shown = await page({
      ...GAME,
      vegas_pick: "BAL",
      spread_line: -3,
      disagreement: true,
      qb_uncertain: true,
    });

    expect(shown).toContain("Vegas: Ravens by 3 · Differs from the model");
    expect(shown).toContain("quarterback had to be guessed");
  });

  it("shows a neutral site, a wrong pick and no favorite", async () => {
    const shown = await page({
      ...GAME,
      status: "final",
      away_score: 24,
      home_score: 17,
      model_correct: false,
      vegas_pick: null,
      factors: [{ factor: "neutral site", favors: "CIN", push: 0.1 }],
    });

    expect(shown).toContain("Baltimore Ravens vs Cincinnati Bengals");
    expect(shown).toContain("8:15 PM ET · Neutral site");
    expect(shown).toContain("✗ Wrong");
    expect(shown).toContain("Vegas: no favorite");
  });

  it("labels a toss-up", async () => {
    expect(await page({ ...GAME, confidence: 0.51 })).toContain("8:15 PM ET · Toss-up");
    expect(await page(GAME)).not.toContain("Toss-up");
  });

  it("says what is missing", async () => {
    const shown = await page({ ...GAME, explanation: null, factors: null, stats: null });

    expect(shown).toContain("No explanation for this pick yet.");
    expect(shown).toContain("factors weren&#x27;t saved");
    expect(shown).toContain("team numbers weren&#x27;t saved");
  });

  it("says when there is no such game", async () => {
    expect(await page(null)).toContain("That game isn&#x27;t available right now.");
  });
});
