import { describe, expect, it } from "vitest";
import type { Game } from "@/lib/api";
import { chances, kickoffDay, kickoffTime, kickoffWeekday, nickname, percent, weekName } from "@/lib/format";

describe("chances", () => {
  it("add to 100 for an away pick on a rounding edge", () => {
    const game = { pick: "BAL", home_team: "CIN", confidence: 0.705 } as Game;
    const { away, home } = chances(game);

    expect(away + home).toBe(100);
    expect(away).toBe(Math.round(70.5));
  });
});

describe("percent", () => {
  it("rounds to a whole percent", () => {
    expect(percent(0.707)).toBe("71%");
    expect(percent(1 - 0.311)).toBe("69%");
  });
});

describe("kickoff day and time", () => {
  it("are shown in Eastern time", () => {
    expect(kickoffDay("2026-12-31T20:15:00-05:00")).toBe("Thursday, Dec 31");
    expect(kickoffTime("2026-12-31T20:15:00-05:00")).toBe("8:15 PM ET");
  });

  it("are converted from other time zones", () => {
    // Monday in UTC, still Sunday evening in the east
    expect(kickoffDay("2027-01-04T01:15:00Z")).toBe("Sunday, Jan 3");
    expect(kickoffWeekday("2027-01-04T01:15:00Z")).toBe("Sun");
    expect(kickoffTime("2027-01-04T01:15:00Z")).toBe("8:15 PM ET");
  });
});

describe("nickname", () => {
  it("is the last word of a team's name", () => {
    expect(nickname("Jacksonville Jaguars")).toBe("Jaguars");
    expect(nickname("San Francisco 49ers")).toBe("49ers");
  });
});

describe("weekName", () => {
  it.each([
    [1, "Week 1"],
    [18, "Week 18"],
    [19, "Wild Card"],
    [20, "Divisional Round"],
    [21, "Conference Championship"],
    [22, "Super Bowl"],
  ])("calls week %i %s", (week, name) => {
    expect(weekName(week)).toBe(name);
  });
});
