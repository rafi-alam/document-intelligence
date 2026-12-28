import { render } from "@testing-library/react";
import { expect, it } from "vitest";

import { Highlight } from "@/features/search/highlight";

function marked(text: string, words: string): string[] {
  const { container } = render(<Highlight text={text} words={words} />);
  expect(container.textContent).toBe(text);
  return [...container.querySelectorAll("mark")].map((mark) => mark.textContent);
}

it.each([
  ["Meghna Office, old Meghna", "meghna", ["Meghna", "Meghna"]],
  ["Invoice INV 204", "inv-204", ["INV 204"]],
  ["Paper and newspaper", "pap", ["Pap"]],
  ["a (b) c", "( [", []],
  ["<b>bold</b>", "bold", ["bold"]],
])("marks in %j the words %j", (text, words, expected) => {
  expect(marked(text, words)).toEqual(expected);
});
