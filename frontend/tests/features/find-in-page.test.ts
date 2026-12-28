import { describe, expect, it } from "vitest";

import { findInPage, type TextBox } from "@/features/review/find-in-page";

/** Every character is 10 wide, so that places are easy to count. */
function box(text: string, x: number, y: number): TextBox {
  return { text, x, y, width: text.length * 10, height: 12 };
}

describe("findInPage", () => {
  const page = [
    box("35,400.00", 300, 100),
    box("Total (BDT)", 0, 101),
    box("Tax", 0, 60),
    box("4,500.00", 300, 60),
  ];

  it("marks only the value in the line", () => {
    expect(findInPage(page, "Total (BDT) 35,400.00", "35,400.00")).toEqual({
      x: 300,
      y: 100,
      width: 90,
      height: 12,
    });
  });

  it("marks the part of a longer text", () => {
    const line = [box("Invoice number INV-7", 0, 0)];
    expect(findInPage(line, "Invoice number INV-7", "INV-7")).toMatchObject({ x: 150, width: 50 });
  });

  it("marks the line if the value is written in another way", () => {
    expect(findInPage(page, "Tax 4,500.00", "4500")).toMatchObject({ x: 0, y: 60, width: 380 });
  });

  it("does not take the end of a longer number for the value", () => {
    const line = [box("1,250.00 and 250.00", 0, 0)];
    expect(findInPage(line, "1,250.00 and 250.00", "250.00")).toMatchObject({ x: 130, width: 60 });
  });

  it("treats signs in a value as text and not as a pattern", () => {
    const line = [box("Paper (A4) *new*", 0, 0)];
    expect(findInPage(line, "Paper (A4) *new*", "Paper (A4) *new*")).toMatchObject({ width: 160 });
  });

  it("finds nothing on another page", () => {
    expect(findInPage(page, "Grand total 1.00", "1.00")).toBeNull();
    expect(findInPage([], "Total", "Total")).toBeNull();
  });
});
