import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import NotFound from "@/app/not-found";

it("says the page is missing and links back to the picks", () => {
  const html = renderToStaticMarkup(<NotFound />);

  expect(html).toContain("Page Not Found");
  expect(html).toContain('href="/"');
});
