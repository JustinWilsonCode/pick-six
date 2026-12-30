import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import { Header } from "@/components/Header";

const usePathname = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ usePathname }));

/** The labels marked as the current page at this address. */
function current(path: string) {
  usePathname.mockReturnValue(path);
  const html = renderToStaticMarkup(<Header />);
  return [...html.matchAll(/aria-current="page"[^>]*>([^<]+)</g)].map((match) => match[1]);
}

it.each([
  ["/", "This Week"],
  ["/games/2026_17_BAL_CIN", "This Week"],
  ["/record", "Record"],
  ["/about", "About"],
])("marks the current page at %s", (path, label) => {
  expect(current(path)).toEqual([label]);
});

it("marks nothing on an unknown page", () => {
  expect(current("/nope")).toEqual([]);
});
