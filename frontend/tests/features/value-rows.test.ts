import { describe, expect, it } from "vitest";

import type { Finding, Verification } from "@/api/types";
import {
  describeQuestions,
  groupFindings,
  groupTitle,
  toMatch,
  toRows,
} from "@/features/review/value-rows";

import { field, finding, invoice, match, validation } from "../support/samples";

function rowOf(name: string, shown = invoice(), findings: Finding[] = [], matches = [match()]) {
  const rows = toRows({
    invoice: shown,
    validation: validation(findings),
    matches,
    shown: matches[0] ?? null,
  });
  return rows.find((row) => row.field === name);
}

describe("groupFindings", () => {
  it("keeps the findings of one comparison together", () => {
    const groups = groupFindings([
      finding({ id: "a", verification_id: "v" }),
      finding({ id: "b" }),
      finding({ id: "c", verification_id: "v" }),
    ]);
    expect(groups.map((group) => group.map(({ id }) => id))).toEqual([["a", "c"], ["b"]]);
  });

  it("keeps wrong line items together", () => {
    const wrong = [1, 2].map((position) =>
      finding({ id: `${position}`, rule: "line_total_mismatch", line_item: position }),
    );
    const groups = groupFindings(wrong);
    expect(groups).toHaveLength(1);
    expect(groupTitle(groups[0], [])).toBe("2 line items do not add up");
  });
});

describe("toRows", () => {
  it("names the other document when its values are not beside the invoice", () => {
    const second = match({ verificationId: "w", filename: "list.xlsx" });
    const open = finding({ rule: "cross_document_mismatch", verification_id: "w" });
    const row = rowOf("total", invoice(), [open], [match(), second]);
    expect(row).toMatchObject({
      isOpen: true,
      result: "Differs by 900.00",
      other: { filename: "list.xlsx", value: "34500.00" },
      suggestion: "34500.00",
    });
  });

  it("says that a person accepted a difference, and suggests nothing", () => {
    const acceptance = { id: "x", reason: "ok", accepted_by: "rafi", accepted_at: "" };
    const row = rowOf("total", invoice(), [finding({ acceptance })]);
    expect(row).toMatchObject({
      isOpen: false,
      result: "Accepted. Should be 34,500.00",
      suggestion: null,
    });
  });

  it("shows what the document says when a person corrected it", () => {
    const correction = { extracted_value: "35400.00" } as never;
    const corrected = invoice({ total: field("34500.00", { state: "corrected", correction }) });
    expect(rowOf("total", corrected)?.result).toBe("Corrected. It says 35,400.00");
  });

  it("does not repeat a question that a person accepted", () => {
    const uncertain = invoice({ tax: field("1.00", { state: "uncertain" }) });
    const acceptance = { id: "x", reason: "ok", accepted_by: "rafi", accepted_at: "" };
    const about = finding({ rule: "unconfirmed_field", field: "tax", expected_value: null });
    expect(rowOf("tax", uncertain, [about])?.isDoubtful).toBe(true);
    expect(rowOf("tax", uncertain, [{ ...about, acceptance }])?.isOpen).toBe(false);
  });

  it("counts the open questions", () => {
    const poor = invoice({
      tax: field("1.00", { state: "uncertain" }),
      total: field("2.00", { state: "unreadable" }),
      currency: field(null),
    });
    const missing = finding({ rule: "missing_field", field: "currency" });
    const rows = toRows({
      invoice: poor,
      validation: validation([missing]),
      matches: [],
      shown: null,
    });
    expect(describeQuestions(rows)).toBe("2 values to confirm, 1 not in the document");
    expect(rows.slice(0, 3).every(({ isOpen }) => isOpen)).toBe(true);
  });
});

it("reads a comparison from the side of the document that is open", () => {
  const verification = {
    id: "v",
    document_a: { document_id: "other", filename: "a.pdf", position: 1 },
    document_b: { document_id: "document-1", filename: "b.xlsx", position: 3 },
    comparisons: [
      { field: "tax", document_a_value: "1", document_b_value: "2", status: "mismatch" },
      { field: "line_items[1].tax", document_a_value: "1", document_b_value: "2" },
    ],
  } as unknown as Verification;
  const { filename, values } = toMatch(verification, "document-1");
  expect(filename).toBe("a.pdf");
  expect(Object.keys(values)).toEqual(["tax"]);
  expect(values.tax?.value).toBe("1");
});
