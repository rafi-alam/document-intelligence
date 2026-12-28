import { describe, expect, it } from "vitest";

import {
  formatAmount,
  formatDay,
  formatMoment,
  formatQuantity,
  formatSeconds,
  formatSize,
  parseAmount,
  plural,
} from "@/format/values";

describe("amounts", () => {
  it.each([
    ["34500", "34,500.00"],
    ["-1234567.5", "-1,234,567.50"],
    ["0.125", "0.125"],
    ["12345678901234567.89", "12,345,678,901,234,567.89"],
    ["not a number", "not a number"],
  ])("shows %s as %s", (value, shown) => expect(formatAmount(value)).toBe(shown));

  it.each([
    ["10.00", "10"],
    ["2.50", "2.5"],
    ["1000", "1,000"],
  ])("shows the quantity %s as %s", (value, shown) => expect(formatQuantity(value)).toBe(shown));

  it.each([
    [" 34,500.00 ", "34500.00"],
    ["-12", "-12"],
    ["3,45,00", null],
    ["1.234,50", null],
    ["12 BDT", null],
    ["", null],
  ])("reads what a person typed: %j", (typed, value) => expect(parseAmount(typed)).toBe(value));
});

describe("days and moments", () => {
  it("keeps the day of an invoice in every time zone", () => {
    expect(formatDay("2026-12-16")).toBe("16 December 2026");
    expect(formatDay("2026-12-16", "short")).toBe("16 Dec 2026");
    expect(formatDay("soon")).toBe("soon");
  });

  it("shows a moment on the clock of the person", () => {
    // The tests run with the clock of Dhaka, six hours ahead.
    expect(formatMoment("2026-12-27T19:30:00Z")).toBe("28 Dec 2026, 01:30");
  });
});

it("shows sizes, durations and counts", () => {
  expect([40, 7000, 1_500_000, 50_000_000].map(formatSize)).toEqual([
    "40 bytes",
    "7 KB",
    "1.4 MB",
    "48 MB",
  ]);
  expect([null, 0.42, 75].map(formatSeconds)).toEqual(["No data yet", "0.4 s", "1 min 15 s"]);
  expect([plural(1, "page"), plural(1200, "page")]).toEqual(["1 page", "1,200 pages"]);
});
