/** Shows values of an invoice, and turns what a person types into a request. */
import type { CorrectionRequest, Invoice, InvoiceField, LineItem } from "@/api/types";
import { formatAmount, formatDay, formatQuantity, parseAmount } from "@/format/values";
import {
  fieldLabel,
  HEADER_FIELDS,
  LINE_FIELDS,
  type HeaderField,
  type LineField,
} from "@/format/words";

type AnyField = HeaderField | LineField;
type Kind = "text" | "day" | "currency" | "amount" | "quantity";

const KINDS: Partial<Record<AnyField, Kind>> = {
  invoice_date: "day",
  currency: "currency",
  subtotal: "amount",
  tax: "amount",
  total: "amount",
  unit_price: "amount",
  line_total: "amount",
  quantity: "quantity",
};

export function kindOf(field: AnyField): Kind {
  return KINDS[field] ?? "text";
}

export function displayValue(field: AnyField, value: string | null): string {
  if (value === null) return "No value";
  switch (kindOf(field)) {
    case "day":
      return formatDay(value);
    case "amount":
      return formatAmount(value);
    case "quantity":
      return formatQuantity(value);
    default:
      return value;
  }
}

/** Values that a person typed, by the name of the field: "total", or "3.quantity" in line 3. */
export type Typed = Record<string, string>;

export function inputName(field: AnyField, lineItem: number | null): string {
  return lineItem === null ? field : `${lineItem}.${field}`;
}

export interface Draft {
  request: Pick<CorrectionRequest, "fields" | "line_items">;
  /** What is wrong with a typed value, by the name of its field. */
  problems: Record<string, string>;
  hasChanges: boolean;
}

/** Only what differs from the invoice is sent. An empty box says that there is no value. */
export function toDraft(invoice: Invoice, typed: Typed): Draft {
  const problems: Draft["problems"] = {};
  let hasChanges = false;

  function collect<Field extends AnyField>(
    names: readonly Field[],
    row: Record<Field, InvoiceField>,
    lineItem: number | null,
  ): Partial<Record<Field, string | null>> {
    const changes: Partial<Record<Field, string | null>> = {};
    for (const field of names) {
      const name = inputName(field, lineItem);
      if (!(name in typed)) continue;
      const { value, problem } = parseTyped(field, typed[name]);
      if (problem) problems[name] = problem;
      else if (!isSame(field, value, row[field].value)) {
        changes[field] = value;
        hasChanges = true;
      }
    }
    return changes;
  }

  const fields = collect(HEADER_FIELDS, invoice, null);
  const lineItems = invoice.line_items
    .map((item: LineItem) => ({
      position: item.position,
      ...collect(LINE_FIELDS, item, item.position),
    }))
    .filter((changes) => Object.keys(changes).length > 1);
  return { request: { fields, line_items: lineItems }, problems, hasChanges };
}

function parseTyped(field: AnyField, typed: string): { value: string | null; problem?: string } {
  const text = typed.trim();
  if (!text) return { value: null };
  switch (kindOf(field)) {
    case "amount":
    case "quantity": {
      const value = parseAmount(text);
      if (value !== null) return { value };
      const example = kindOf(field) === "amount" ? "34500.00" : "10";
      return { value, problem: `${fieldLabel(field)}: enter a number such as ${example}.` };
    }
    case "currency": {
      const value = text.toUpperCase();
      if (/^[A-Z]{3}$/.test(value)) return { value };
      return { value: null, problem: "Currency: enter a code such as BDT, USD or EUR." };
    }
    default:
      return { value: text };
  }
}

function isSame(field: AnyField, a: string | null, b: string | null): boolean {
  if (a === null || b === null || !["amount", "quantity"].includes(kindOf(field))) return a === b;
  return shortest(a) === shortest(b);
}

/** 0500.10 and 500.1 are the same amount. */
function shortest(amount: string): string {
  const [whole, decimals = ""] = amount.split(".");
  const text = `${whole.replace(/^(-?)0+(?=\d)/, "$1")}.${decimals.replace(/0+$/, "")}`;
  return text === "-0." ? "0." : text;
}
