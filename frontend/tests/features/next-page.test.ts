import { expect, it } from "vitest";

import { safeNextPage } from "@/features/session/next-page";

it("goes back to a page of the app", () => {
  expect(safeNextPage("/documents?status=failed")).toBe("/documents?status=failed");
  expect(safeNextPage(null)).toBe("/");
});

it.each([
  "https://evil.example",
  "//evil.example",
  "/\\evil.example",
  "/.//evil.example",
  "/a/..//evil.example",
  "javascript:alert(1)",
  "documents",
])("does not leave the app for %s", (next) => expect(safeNextPage(next)).toBe("/"));
