import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import Home from "@/app/page";

const getApi = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ getApi }));
afterEach(() => getApi.mockReset());

const TOTAL = { judged: 0, model_correct: 0, vegas_correct: 0 };
const RECORD = { season: 2026, total: TOTAL, weeks: [{ week: 17 }, { week: 18 }] };
const GAMES = { season: 2026, week: 18, games: [] };

/** The page for this address, as plain text. */
async function page(query: { week?: string } = {}) {
  const element = await Home({ params: Promise.resolve({}), searchParams: Promise.resolve(query) });
  const html = renderToStaticMarkup(element);
  return html.replace(/<!-- -->/g, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
}

describe("Home", () => {
  it("shows the latest week unless another is asked for", async () => {
    getApi.mockResolvedValueOnce(RECORD).mockResolvedValueOnce(GAMES);
    await page();
    expect(getApi).toHaveBeenLastCalledWith("/api/v1/games?week=18");

    getApi.mockResolvedValueOnce(RECORD).mockResolvedValueOnce({ ...GAMES, week: 17 });
    expect(await page({ week: "17" })).toContain("Week 17 picks");
    expect(getApi).toHaveBeenLastCalledWith("/api/v1/games?week=17");
  });

  /** A made-up pick of the home team. */
  const game = (id: string, day: number, confidence: number, disagreement = false) => ({
    game_id: id,
    disagreement,
    confidence,
    kickoff: `2027-01-${day}T13:00:00-05:00`,
    away_team: `AW${id}`,
    home_team: `HO${id}`,
    pick: `HO${id}`,
    away_team_name: `Away Visitors${id}`,
    home_team_name: `Home Hosts${id}`,
    home_win_probability: confidence,
    status: "pending",
  });

  it("sums up the week and heads each day", async () => {
    const games = [game("1", 10, 0.6, true), game("2", 10, 0.9), game("3", 11, 0.7)];
    getApi.mockResolvedValueOnce(RECORD).mockResolvedValueOnce({ ...GAMES, games });

    const shown = await page();

    expect(shown).toContain("Season record No results yet");
    expect(shown).toContain("Most confident pick Hosts2 90%");
    expect(shown).toContain("Disagreements with Vegas 1 of 3");
    expect(shown.match(/Sunday, Jan 10/g)).toHaveLength(1);
    expect(shown.indexOf("Sunday, Jan 10")).toBeLessThan(shown.indexOf("Monday, Jan 11"));
  });

  it("names a visiting team that is the most confident pick", async () => {
    const games = [{ ...game("1", 10, 0.8), pick: "AW1" }];
    getApi.mockResolvedValueOnce(RECORD).mockResolvedValueOnce({ ...GAMES, games });

    expect(await page()).toContain("Most confident pick Visitors1 80%");
  });

  it("shows the season record once games are judged", async () => {
    const total = { judged: 16, model_correct: 10, vegas_correct: 11 };
    getApi.mockResolvedValueOnce({ ...RECORD, total }).mockResolvedValueOnce(GAMES);

    const shown = await page();

    expect(shown).toContain("Season record 10 of 16 Vegas favorite: 11 of 16");
  });

  it.each(["3", "abc", ""])("says there are no picks for week %j", async (week) => {
    getApi.mockResolvedValueOnce(RECORD);

    expect(await page({ week })).toContain("no picks for that week");
  });

  it("says so when the record can't be fetched", async () => {
    getApi.mockResolvedValueOnce(null);

    expect(await page()).toContain("available right now");
  });

  it("says so when the games can't be fetched", async () => {
    getApi.mockResolvedValueOnce(RECORD).mockResolvedValueOnce(null);

    expect(await page()).toContain("available right now");
  });
});
