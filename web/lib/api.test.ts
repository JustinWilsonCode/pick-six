import { afterEach, expect, it, vi } from "vitest";
import { getApi } from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("returns what the API answers", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ season: 2026 }));

  expect(await getApi("/api/v1/record")).toEqual({ season: 2026 });
});

it.each([
  ["an error status", async () => new Response("", { status: 503 })],
  ["no connection", async () => Promise.reject(new Error("refused"))],
  ["an answer that isn't JSON", async () => new Response("oops")],
])("returns null and logs %s", async (_, fetch) => {
  vi.stubGlobal("fetch", fetch);
  const log = vi.spyOn(console, "error").mockImplementation(() => {});

  expect(await getApi("/api/v1/record")).toBeNull();
  expect(log).toHaveBeenCalledOnce();
});
