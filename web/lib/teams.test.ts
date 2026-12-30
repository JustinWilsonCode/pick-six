import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { TEAMS } from "@/lib/teams";

it("has a color and logo for every team the API knows", () => {
  const python = readFileSync(new URL("../../ml/teams.py", import.meta.url), "utf8");
  const codes = [...python.matchAll(/"([A-Z]+)": "/g)].map((match) => match[1]);

  expect(codes).toHaveLength(32);
  expect(Object.keys(TEAMS).sort()).toEqual(codes.sort());
});
