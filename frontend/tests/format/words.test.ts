import { describe, expect, it } from "vitest";

import { fieldLabel, findingTitle, readable, reasonText } from "@/format/words";

import { finding } from "../support/samples";

it.each([
  ["supplier_name", "Supplier"],
  ["line_items[2].unit_price", "Line item 2, unit price"],
  ["line_items[2]", "Line item 2"],
  ["something_new", "Something new"],
])("names the field %s", (name, label) => expect(fieldLabel(name)).toBe(label));

describe("texts of the backend", () => {
  it.each([
    ["subtotal 30000.00 is right", "Subtotal 30,000.00 is right"],
    ["The invoice_date is missing", "The invoice date is missing"],
    ["1 invoice(s) in 3 page(s)", "1 invoice in 3 pages"],
    ["Invoice INV-20260417.10 is a copy", "Invoice INV-20260417.10 is a copy"],
    ["Same as in scan_2026.pdf", "Same as in scan_2026.pdf"],
  ])("makes %j readable", (text, shown) => expect(readable(text)).toBe(shown));
});

it("gives findings a title", () => {
  expect(findingTitle(finding())).toBe("The total does not add up");
  expect(findingTitle(finding({ rule: "missing_field", field: "currency" }))).toBe(
    "The currency is missing",
  );
  expect(findingTitle(finding({ rule: "line_total_mismatch", line_item: 3 }))).toBe(
    "Line item 3 does not add up",
  );
});

it("explains a reason that it does not know in general words", () => {
  expect(reasonText("day_and_month_unclear")).toContain("swapped");
  expect(reasonText("brand_new_reason")).toBe("This value could not be read with certainty.");
});
