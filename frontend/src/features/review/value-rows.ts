/** Works out what the list of values says about each one: the result, and what a person can do. */
import type {
  Comparison,
  Finding,
  FindingRule,
  Invoice,
  Validation,
  Verification,
} from "@/api/types";
import { orient } from "@/features/comparisons/orient";
import { formatAmount, plural } from "@/format/values";
import {
  findingTitle,
  HEADER_FIELDS,
  isHeaderField,
  reasonText,
  type HeaderField,
} from "@/format/words";

import { displayValue, kindOf } from "./values";

/** These are about two invoices, so another value in this one is rarely the answer. */
const ABOUT_COPIES: readonly FindingRule[] = [
  "duplicate_invoice",
  "duplicate_invoice_number",
  "possible_duplicate",
  "uncertain_match",
];

/** What another document says about the same invoice. */
export interface Match {
  verificationId: string;
  filename: string;
  documentId: string;
  position: number;
  values: Partial<
    Record<HeaderField, Pick<Comparison, "status" | "difference"> & { value: string | null }>
  >;
}

export function toMatch(verification: Verification, documentId: string): Match {
  const { isA, there } = orient(verification, documentId);
  const values: Match["values"] = {};
  for (const { field, status, difference, ...sides } of verification.comparisons) {
    if (!isHeaderField(field)) continue;
    const value = isA ? sides.document_b_value : sides.document_a_value;
    values[field] = { status, difference, value };
  }
  return {
    verificationId: verification.id,
    filename: there.filename,
    documentId: there.document_id,
    position: there.position,
    values,
  };
}

/** Findings that were made together, and are accepted together. */
export function groupFindings(findings: Finding[]): Finding[][] {
  const groups = new Map<string, Finding[]>();
  for (const finding of findings) {
    const together = finding.rule === "line_total_mismatch" ? finding.rule : finding.id;
    const key = finding.verification_id ?? together;
    groups.set(key, [...(groups.get(key) ?? []), finding]);
  }
  return [...groups.values()];
}

export function groupTitle(findings: Finding[], matches: Match[]): string {
  const [first] = findings;
  const count = findings.length;
  if (findings.every(({ rule }) => rule === "cross_document_mismatch")) {
    const { filename = "another document" } = matchOf(first, matches) ?? {};
    return `${plural(count, "value")} ${count === 1 ? "differs" : "differ"} from ${filename}`;
  }
  if (count > 1 && first.rule === "line_total_mismatch") {
    return `${plural(count, "line item")} do not add up`;
  }
  return findingTitle(first);
}

export function matchOf(finding: Finding, matches: Match[]): Match | undefined {
  return matches.find(({ verificationId }) => verificationId === finding.verification_id);
}

/** Whether the row of the value already says all there is to say. */
export function isExplainedInRow(finding: Finding): boolean {
  const isDifference = finding.rule === "cross_document_mismatch";
  return isShownInRow(finding) && (isDifference || finding.expected_value !== null);
}

/** Findings that the list asks about value by value. */
export function isQuestion({ rule, field }: Finding): boolean {
  return (rule === "missing_field" || rule === "unconfirmed_field") && isHeaderField(field);
}

function isShownInRow(finding: Finding): boolean {
  return (
    isHeaderField(finding.field) &&
    finding.line_item === null &&
    !ABOUT_COPIES.includes(finding.rule)
  );
}

export type Tone = "good" | "warn" | "error" | "plain";

export interface ValueRow {
  field: HeaderField;
  /** A person still has to look at it. */
  isOpen: boolean;
  tone: Tone;
  result: string;
  /** More about the result. */
  note: string;
  /** The same value in the other document, if it differs. */
  other: { filename: string; value: string } | null;
  /** A value that would solve the problem. */
  suggestion: string | null;
  /** Read, but not for certain. The value can be right as it is. */
  isDoubtful: boolean;
  /** The value is not in the document, which a person can accept. */
  missing: Finding | null;
}

interface Context {
  invoice: Invoice;
  /** Null while the checks run. */
  validation: Validation | null;
  matches: Match[];
  /** The one whose values are shown beside those of the invoice, if there is room for that. */
  shown: Match | null;
}

/** The rows that need a person come first. */
export function toRows(context: Context): ValueRow[] {
  const rows = HEADER_FIELDS.map((field) => toRow(field, context));
  return [...rows.filter(({ isOpen }) => isOpen), ...rows.filter(({ isOpen }) => !isOpen)];
}

function toRow(field: HeaderField, { invoice, validation, matches, shown }: Context): ValueRow {
  const { value, state, text, reason, correction } = invoice[field];
  const findings =
    validation?.findings.filter(
      (finding) => finding.field === field && finding.requires_review && isShownInRow(finding),
    ) ?? [];
  const isDoubtful = state === "uncertain" || state === "unreadable";
  const open = findings.find(({ acceptance }) => !acceptance);
  const finding = open ?? findings[0];
  const row: ValueRow = {
    field,
    isOpen: open !== undefined || (isDoubtful && !finding?.acceptance),
    tone: "plain",
    result: "",
    note: correction ? describeCorrection(field, correction.extracted_value, value) : "",
    other: null,
    suggestion: null,
    isDoubtful: false,
    missing: null,
  };

  if (isDoubtful && row.isOpen && (!open || open.rule === "unconfirmed_field")) {
    const isAsRead = text === value || text === displayValue(field, value);
    const reads = text && !isAsRead ? `The document reads “${text}”. ` : "";
    return {
      ...row,
      tone: "warn",
      result: state === "uncertain" ? "Uncertain" : "Unreadable",
      note: reads + reasonText(reason),
      isDoubtful: true,
    };
  }
  if (finding) {
    const match = matchOf(finding, matches);
    const compared = match?.values[field];
    const isMissing = finding.rule === "missing_field";
    const result = isMissing
      ? "Missing"
      : finding.rule === "cross_document_mismatch"
        ? describeDifference(compared)
        : finding.expected_value
          ? `Should be ${displayValue(field, finding.expected_value)}`
          : findingTitle(finding);
    return {
      ...row,
      tone: finding.acceptance ? "warn" : finding.severity === "error" ? "error" : "warn",
      result: finding.acceptance ? `Accepted. ${result}` : result,
      note: isMissing && open ? "Not in the document. Nothing was guessed." : row.note,
      other: match && compared?.value ? { filename: match.filename, value: compared.value } : null,
      suggestion: open ? (compared?.value ?? finding.expected_value) : null,
      missing: open && isMissing ? open : null,
    };
  }
  if (correction) return { ...row, tone: "good", result: row.note, note: "" };
  // The comparison is about the values before the last change.
  if (!validation) return row;
  const likeness = shown?.values[field];
  const isSpelledAlike = kindOf(field) !== "text" || likeness?.value === value;
  if (likeness?.status === "match" && isSpelledAlike) {
    return { ...row, tone: "good", result: "Same" };
  }
  // Such as Ltd and Limited, which the checks take as the same.
  if (likeness?.status === "match" || likeness?.status === "similar") {
    return { ...row, tone: "good", result: "Same, written differently" };
  }
  if (likeness?.status === "mismatch") {
    return { ...row, tone: "warn", result: describeDifference(likeness) };
  }
  if (value === null) return { ...row, result: "Not every invoice shows this" };
  if (validation.checks[field] === "passed" && field in PASSED) {
    return { ...row, tone: "good", result: PASSED[field] ?? "" };
  }
  return row;
}

const PASSED: Partial<Record<HeaderField, string>> = {
  subtotal: "Equals the line items",
  tax: "Agrees with the document",
  total: "Equals subtotal plus tax",
};

function describeCorrection(field: HeaderField, before: string | null, now: string | null): string {
  if (before === now) return "Confirmed by a person";
  if (before === null) return "Entered by a person";
  return `Corrected. It says ${displayValue(field, before)}`;
}

function describeDifference(compared: Pick<Comparison, "difference"> | undefined): string {
  return compared?.difference ? `Differs by ${formatAmount(compared.difference)}` : "Different";
}

/** Such as "2 values to confirm, 1 not in the document". Empty if nothing is asked. */
export function describeQuestions(rows: ValueRow[]): string {
  const missing = rows.filter((row) => row.missing).length;
  const doubtful = rows.filter((row) => row.isDoubtful).length;
  if (!doubtful) return missing ? `${plural(missing, "value")} not in the document` : "";
  const toConfirm = `${plural(doubtful, "value")} to confirm`;
  return missing ? `${toConfirm}, ${missing} not in the document` : toConfirm;
}
