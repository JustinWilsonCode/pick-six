// Which of the model's factors to chart, and what to call them. These follow the rules in
// ml/explain.py, so the chart never claims more than the written explanation.

import type { Factor } from "@/lib/api";

// null means "leave it out"
const LABELS: Record<string, string | null> = {
  "team rating": "Team Rating",
  "win record": "Win Record",
  "recent scoring": "Recent Scoring",
  "play efficiency": "Play-By-Play Stats",
  quarterback: "Quarterback",
  rest: "Rest",
  "home field": "Home Field",
  "neutral site": null,
};

const SMALLEST = 0.05; // a weaker push is too small to mention
const SMALLEST_SCALE = 0.5; // so a weak top factor doesn't fill the chart
const MOST_BARS = 4; // only the biggest, so the chart stays easy to scan

export type Bar = {
  label: string;
  favors: string;
  strength: "strong" | "moderate" | "slight";
  length: number; // share of the longest bar there is room for, 0 to 1
};

export function factorBars(factors: Factor[]): Bar[] {
  const scale = Math.max(SMALLEST_SCALE, ...factors.map((factor) => factor.push));

  const bars: Bar[] = factors.flatMap(({ factor, favors, push }) => {
    const label = factor in LABELS ? LABELS[factor] : factor;
    if (!label || push < SMALLEST) return [];
    const strength = push >= 0.25 ? "strong" : push >= 0.1 ? "moderate" : "slight";
    return [{ label, favors, strength, length: push / scale }];
  });

  return bars.sort((a, b) => b.length - a.length).slice(0, MOST_BARS);
}
