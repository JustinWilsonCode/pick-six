import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { GameCard } from "@/components/GameCard";
import type { Game } from "@/lib/api";

const PENDING: Game = {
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
};
const FINAL: Game = { ...PENDING, status: "final", away_score: 17, home_score: 24 };

/** The card as plain text, the way a visitor reads it. */
function text(game: Game) {
  const html = renderToStaticMarkup(<GameCard game={game} />);
  return html.replace(/<!-- -->/g, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
}

describe("GameCard", () => {
  it("links to the game's page", () => {
    const html = renderToStaticMarkup(<GameCard game={PENDING} />);

    expect(html).toContain('href="/games/2026_17_BAL_CIN"');
  });

  it("shows the kickoff and each team's chance before a game", () => {
    const card = text(PENDING);

    expect(card).toContain("Thu 8:15 PM ET");
    expect(card).toContain("Ravens 29%");
    expect(card).toContain("Bengals PICK 71%");
    expect(card).toContain("Vegas: Bengals");
    expect(card).not.toMatch(/Correct|Wrong|Differs/);
  });

  it("never adds up to more than 100%", () => {
    const card = text({ ...PENDING, confidence: 0.515, home_win_probability: 0.515 });

    expect(card).toContain("Ravens 48%");
    expect(card).toContain("Bengals PICK 52%");
  });

  it("labels a pick under 55% as a toss-up", () => {
    expect(text({ ...PENDING, confidence: 0.544 })).toContain("8:15 PM ET · Toss-up");
    expect(text({ ...PENDING, confidence: 0.545 })).not.toContain("Toss-up");
  });

  it("flags a disagreement with Vegas", () => {
    const card = text({ ...PENDING, vegas_pick: "BAL", disagreement: true });

    expect(card).toContain("Vegas: Ravens");
    expect(card).toContain("Differs from Vegas");
  });

  it("says when there is no favorite", () => {
    expect(text({ ...PENDING, vegas_pick: null })).toContain("Vegas: no favorite");
  });

  it("shows the score and that the model was right", () => {
    const card = text({ ...FINAL, winner: "CIN", model_correct: true });

    expect(card).toContain("Final · Thu ✓ Correct");
    expect(card).toContain("Bengals PICK 24");
    expect(card).toContain("Model had Bengals at 71%");
  });

  it("shows that the model was wrong", () => {
    expect(text({ ...FINAL, winner: "BAL", model_correct: false })).toContain("✗ Wrong");
  });

  it("marks a tie neither right nor wrong", () => {
    expect(text(FINAL)).not.toMatch(/Correct|Wrong/);
  });
});
