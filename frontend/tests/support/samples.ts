/** Answers of the backend with made-up values. Each test changes only what it is about. */
import type { Finding, Invoice, InvoiceField, LineItem, Validation } from "@/api/types";
import type { Match } from "@/features/review/value-rows";

export function field(value: string | null, changes: Partial<InvoiceField> = {}): InvoiceField {
  return {
    value,
    state: value === null ? "missing" : "found",
    text: value,
    reason: null,
    source: null,
    correction: null,
    ...changes,
  };
}

export function lineItem(position: number, changes: Partial<LineItem> = {}): LineItem {
  return {
    position,
    description: field("A4 paper"),
    quantity: field("10"),
    unit_price: field("2450.00"),
    tax: field(null),
    line_total: field("24500.00"),
    ...changes,
  } as LineItem;
}

export function invoice(changes: Partial<Invoice> = {}): Invoice {
  return {
    id: "invoice-1",
    document_id: "document-1",
    position: 1,
    invoice_number: field("INV-7"),
    invoice_date: field("2026-12-16"),
    supplier_name: field("Meghna Office Supplies Ltd"),
    customer_name: field("Padma Traders"),
    currency: field("BDT"),
    subtotal: field("30000.00"),
    tax: field("4500.00"),
    total: field("35400.00"),
    line_items: [lineItem(1)],
    ...changes,
  } as Invoice;
}

export function finding(changes: Partial<Finding> = {}): Finding {
  return {
    id: "finding-1",
    rule: "total_mismatch",
    severity: "error",
    field: "total",
    line_item: null,
    description: "subtotal 30000.00 plus tax 4500.00 is 34500.00, but the total is 35400.00.",
    expected_value: "34500.00",
    actual_value: "35400.00",
    requires_review: true,
    verification_id: null,
    acceptance: null,
    ...changes,
  } as Finding;
}

/** The same invoice in another document, with another total and a longer name. */
export function match(changes: Partial<Match> = {}): Match {
  return {
    verificationId: "v",
    filename: "copy.pdf",
    documentId: "document-2",
    position: 1,
    values: {
      supplier_name: { status: "similar", difference: null, value: "Meghna Limited" },
      total: { status: "mismatch", difference: "900.00", value: "34500.00" },
    },
    ...changes,
  };
}

export function validation(findings: Finding[]): Validation {
  return { invoice: { invoice_id: "invoice-1" }, checks: {}, findings } as unknown as Validation;
}
