/** Turns names and codes of the backend into words for people. */
import type { DocumentPage, FileType, Finding, FindingRule, ListedDocument } from "@/api/types";

import { formatAmount } from "./values";

export const HEADER_FIELDS = [
  "invoice_number",
  "invoice_date",
  "supplier_name",
  "customer_name",
  "currency",
  "subtotal",
  "tax",
  "total",
] as const;
export type HeaderField = (typeof HEADER_FIELDS)[number];

export const LINE_FIELDS = ["description", "quantity", "unit_price", "tax", "line_total"] as const;
export type LineField = (typeof LINE_FIELDS)[number];

const FIELD_LABELS: Record<HeaderField | LineField | "line_items", string> = {
  invoice_number: "Invoice number",
  invoice_date: "Invoice date",
  supplier_name: "Supplier",
  customer_name: "Customer",
  currency: "Currency",
  subtotal: "Subtotal",
  tax: "Tax",
  total: "Total",
  description: "Description",
  quantity: "Quantity",
  unit_price: "Unit price",
  line_total: "Line total",
  line_items: "Line items",
};

export function isHeaderField(name: string | null): name is HeaderField {
  return HEADER_FIELDS.includes(name as HeaderField);
}

/** Also understands the names in comparisons, such as line_items[2].quantity. */
export function fieldLabel(name: string): string {
  const inLine = /^line_items\[(\d+)\](?:\.(\w+))?$/.exec(name);
  if (inLine) {
    const line = `Line item ${inLine[1]}`;
    return inLine[2] ? `${line}, ${fieldLabel(inLine[2]).toLowerCase()}` : line;
  }
  return FIELD_LABELS[name as HeaderField] ?? sentence(name.replaceAll("_", " "));
}

function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Names of fields inside a sentence, and long amounts, written for people. */
export function readable(text: string): string {
  return text
    .replace(/ \([a-z_]+\)/g, (code) => (code.includes("_") ? "" : code))
    .replace(/\bline_items\[\d+\](\.\w+)?/g, (name) => fieldLabel(name))
    .replace(/\b[a-z]+_[a-z]+\b/g, (name) =>
      name in FIELD_LABELS ? FIELD_LABELS[name as HeaderField].toLowerCase() : name,
    )
    .replace(/(?<![\w.,/-])-?\d{4,}\.\d+(?![\w-]|\.\w)/g, formatAmount)
    .replace(
      /(\d+) ([a-z ]+)\(s\)/g,
      (_, count: string, noun: string) => `${count} ${noun}${count === "1" ? "" : "s"}`,
    )
    .replace(/line item\(s\)/g, "line items")
    .replace(/^[a-z]/, (letter) => letter.toUpperCase());
}

const RULE_TITLES: Record<FindingRule, string | ((finding: Finding) => string)> = {
  missing_field: (finding) => `${subject(finding)} is missing`,
  unconfirmed_field: (finding) =>
    finding.field === "line_items"
      ? "Some line items are uncertain"
      : `${subject(finding)} is uncertain`,
  mixed_signs: "Only some of the amounts are negative",
  zero_total: "The total is zero",
  future_date: "The invoice date is in the future",
  currency_mismatch: "The currencies do not agree",
  line_total_mismatch: (finding) => `Line item ${finding.line_item} does not add up`,
  subtotal_mismatch: (finding) => `The line items do not add up to the ${finding.field}`,
  tax_mismatch: "The tax does not add up",
  tax_rate_unusual: "The tax is unusually high",
  total_mismatch: "The total does not add up",
  duplicate_invoice: "This invoice is already in another document",
  duplicate_invoice_number: "Another document has this invoice with other values",
  possible_duplicate: "This may be a copy of another invoice",
  cross_document_mismatch: (finding) => `${subject(finding)} differs from another document`,
  uncertain_match: "This may be the same invoice as a row in a list",
};

function subject(finding: Finding): string {
  const label = fieldLabel(finding.field ?? "value");
  return label.startsWith("Line item ") ? label : `The ${label.toLowerCase()}`;
}

export function findingTitle(finding: Finding): string {
  const title = RULE_TITLES[finding.rule];
  return typeof title === "string" ? title : title(finding);
}

const REASONS: Record<string, string> = {
  currency_symbol_is_shared: "Several currencies use this symbol.",
  day_and_month_unclear: "The day and the month could be swapped.",
  different_values_in_parts: "The document shows different values on different pages.",
  not_a_known_currency: "This is not a known currency.",
  not_a_known_date_format: "The date is written in an unknown way.",
  not_a_valid_date: "This day does not exist.",
  percentage_not_amount: "This is a percentage and not an amount.",
  rows_disagree: "The rows of this invoice show different values.",
  several_currencies: "The document shows more than one currency.",
  unclear_number_format: "The decimal point and the thousands separator could be swapped.",
};

/** Why a value needs a check. */
export function reasonText(reason: string | null): string {
  return REASONS[reason ?? ""] ?? "This value could not be read with certainty.";
}

const FILE_TYPES: Record<FileType, string> = {
  pdf: "PDF",
  image: "Image",
  spreadsheet: "Excel",
  csv: "CSV",
};

export function fileKind(document: Pick<ListedDocument, "file_type">): string {
  return FILE_TYPES[document.file_type];
}

export const TEXT_SOURCES: Record<DocumentPage["text_source"], string> = {
  digital: "Text from the file",
  embedded_ocr: "Text that the scanner added",
  ocr: "Text recognised from the picture",
  spreadsheet: "Cells of the sheet",
};
