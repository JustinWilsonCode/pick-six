import { describe, expect, it } from "vitest";
import { factorBars } from "@/lib/factors";

const factor = (name: string, push: number) => ({ factor: name, favors: "CIN", push });

describe("factorBars", () => {
  it("words each factor's strength and sizes it against the largest", () => {
    const bars = factorBars([factor("team rating", 1), factor("rest", 0.1), factor("win record", 0.05)]);

    expect(bars.map((bar) => [bar.label, bar.strength, bar.length])).toEqual([
      ["Team Rating", "strong", 1],
      ["Rest", "moderate", 0.1],
      ["Win Record", "slight", 0.05],
    ]);
  });

  it("changes strength exactly at the thresholds", () => {
    const strengths = [0.25, 0.249, 0.1, 0.099].map(
      (push) => factorBars([factor("rest", push)])[0].strength,
    );

    expect(strengths).toEqual(["strong", "moderate", "moderate", "slight"]);
  });

  it("keeps only the four biggest, largest first", () => {
    const pushes = [0.1, 0.5, 0.2, 0.4, 0.3];
    const bars = factorBars(pushes.map((push) => factor(`factor ${push}`, push)));

    expect(bars.map((bar) => bar.label)).toEqual([
      "factor 0.5",
      "factor 0.4",
      "factor 0.3",
      "factor 0.2",
    ]);
  });

  it("leaves out tiny pushes and the neutral site", () => {
    expect(factorBars([factor("rest", 0.049), factor("neutral site", 0.3)])).toEqual([]);
  });

  it("uses the explanation's wording for play efficiency", () => {
    expect(factorBars([factor("play efficiency", 0.2)])[0].label).toBe("Play-By-Play Stats");
  });

  it("doesn't let a weak top factor fill the chart", () => {
    expect(factorBars([factor("rest", 0.1)])[0].length).toBeCloseTo(0.2);
  });

  it("keeps a factor it has no label for", () => {
    expect(factorBars([factor("weather", 0.3)])[0].label).toBe("weather");
  });
});
