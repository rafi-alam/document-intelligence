import { expect, it } from "vitest";

import { toDraft } from "@/features/review/values";

import { invoice } from "../support/samples";

it("sends only what differs from the invoice", () => {
  const typed = {
    total: "34,500.00",
    tax: "4500",
    currency: "bdt",
    customer_name: "",
    "1.quantity": "12",
  };
  expect(toDraft(invoice(), typed)).toEqual({
    request: {
      fields: { total: "34500.00", customer_name: null },
      line_items: [{ position: 1, quantity: "12" }],
    },
    problems: {},
    hasChanges: true,
  });
});

it("finds nothing to send if the values are the same", () => {
  expect(
    toDraft(invoice(), { total: "35,400.0", supplier_name: " Meghna Office Supplies Ltd " }),
  ).toMatchObject({ hasChanges: false, problems: {} });
});

it("says what is wrong with a typed value", () => {
  const { problems } = toDraft(invoice(), { total: "abc", currency: "taka", "1.quantity": "x" });
  expect(Object.keys(problems)).toEqual(["currency", "total", "1.quantity"]);
  expect(problems.total).toBe("Total: enter a number such as 34500.00.");
});
