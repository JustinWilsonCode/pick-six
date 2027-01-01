import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import RecordPage from "@/app/record/page";
import type { Totals } from "@/lib/api";

const getApi = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ getApi }));
afterEach(() => getApi.mockReset());

const NOTHING: Totals = {
  picks: 16,
  judged: 0,
  model_correct: 0,
  vegas_correct: 0,
  model_brier: null,
  disagreements: 1,
  disagreements_judged: 0,
  model_correct_on_disagreements: 0,
  vegas_correct_on_disagreements: 0,
};
const FINISHED: Totals = {
  ...NOTHING,
  judged: 15,
  model_correct: 9,
  vegas_correct: 10,
  model_brier: 0.21543,
  disagreements_judged: 1,
  model_correct_on_disagreements: 1,
};

const GAME = {
  game_id: "2026_17_NO_ATL",
  week: 17,
  away_team: "NO",
  home_team: "ATL",
  away_team_name: "New Orleans Saints",
  home_team_name: "Atlanta Falcons",
  pick: "ATL",
  confidence: 0.515,
  vegas_pick: "NO",
  disagreement: true,
  status: "pending",
  winner: null,
  model_correct: null,
};

/** The page, as plain text, for a season of these weeks. */
async function page(total: Totals, weeks = [17], games: object[] | null = [GAME]) {
  getApi.mockImplementation(async (path: string) => {
    if (path === "/api/v1/record") {
      return { season: 2026, total, weeks: weeks.map((week) => ({ ...total, week })) };
    }
    return games && { games };
  });
  const html = renderToStaticMarkup(await RecordPage());
  return html.replace(/<!-- -->/g, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
}

describe("RecordPage", () => {
  it("says there are no results before any game finishes", async () => {
    const shown = await page(NOTHING);

    expect(shown).toContain("Model No results yet Fills in as games finish");
    expect(shown).toContain("0 of 1 such games decided");
    expect(shown).toContain("Week 17 16 – – – 1");
    expect(shown).toContain("Week 17 Saints at Falcons Falcons 52% Saints Not played yet");
    expect(shown).not.toContain("0 of 0");
  });

  it("calls a playoff week by its round", async () => {
    const shown = await page(NOTHING, [22], [{ ...GAME, week: 22 }]);

    expect(shown).toContain("Super Bowl 16");
    expect(shown).toContain("Super Bowl Saints at Falcons");
    expect(shown).not.toContain("Week 22");
  });

  it("shows the counts and the Brier score once games finish", async () => {
    const final = { ...GAME, status: "final", winner: "ATL", model_correct: true };

    const shown = await page(FINISHED, [17], [final]);

    expect(shown).toContain("Model 9 of 15 Brier score 0.215");
    expect(shown).toContain("Vegas Favorite 10 of 15");
    expect(shown).toContain("Model 1, Vegas 0");
    expect(shown).toContain("Week 17 16 9 of 15 10 of 15 0.215 1");
    expect(shown).toContain("Saints Model");
  });

  it("copes with a season that has no disagreements", async () => {
    const shown = await page({ ...NOTHING, disagreements: 0 });

    expect(shown).toContain("When They Disagree No results yet No disagreements so far");
    expect(shown).toContain("No disagreements so far.");
    expect(shown).not.toContain("0 of 0");
  });

  it("marks a finished disagreement with no winner as a tie", async () => {
    const tie = { ...GAME, status: "final" };

    expect(await page(FINISHED, [17], [tie])).toContain("Saints Tie");
  });

  it("lists only disagreements, latest week first", async () => {
    const agreed = { ...GAME, game_id: "x", disagreement: false };

    await page(NOTHING, [17, 18], [GAME, agreed]);

    expect(getApi.mock.calls.map(([path]) => path)).toEqual([
      "/api/v1/record",
      "/api/v1/games?week=18",
      "/api/v1/games?week=17",
    ]);
  });

  it("says when the games or the record can't be loaded", async () => {
    expect(await page(NOTHING, [17], null)).toContain("games couldn&#x27;t be loaded");

    getApi.mockResolvedValue(null);
    expect(renderToStaticMarkup(await RecordPage())).toContain("available right now");
  });
});
