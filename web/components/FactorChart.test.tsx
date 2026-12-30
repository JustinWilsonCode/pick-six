import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { FactorChart } from "@/components/FactorChart";
import type { Game } from "@/lib/api";

const GAME = {
  away_team: "BAL",
  home_team: "CIN",
  away_team_name: "Baltimore Ravens",
  home_team_name: "Cincinnati Bengals",
  pick: "CIN",
} as Game;

function chart(favors: string, push = 0.5) {
  const factors = [{ factor: "rest", favors, push }];
  return renderToStaticMarkup(<FactorChart game={GAME} factors={factors} />);
}

it("draws a factor for the home pick to the right, in the pick's color", () => {
  expect(chart("CIN")).toMatch(/rounded-r-full bg-accent" style="left:50%;width:50%"/);
});

it("draws a factor against the pick to the left, in gray", () => {
  expect(chart("BAL")).toMatch(/rounded-l-full bg-muted" style="right:50%;width:50%"/);
});

it("says so when nothing is large enough to chart", () => {
  expect(chart("CIN", 0.01)).toContain("No factor was large enough");
});
