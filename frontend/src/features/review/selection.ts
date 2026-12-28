import type { Invoice, InvoiceField, Source } from "@/api/types";
import { HEADER_FIELDS, LINE_FIELDS, type HeaderField, type LineField } from "@/format/words";

/** A value of the invoice that the person is looking at. */
export interface Selection {
  field: HeaderField | LineField;
  /** Position of the line item, or null for a value of the invoice itself. */
  lineItem: number | null;
  source: Source | null;
  /** As printed in the document. */
  text: string | null;
  /** Chosen by the page itself, which is no reason to scroll to it. */
  isAutomatic?: boolean;
}

/** What to mark on a page. */
export interface Mark {
  quote: string;
  text: string | null;
  isAutomatic: boolean;
}

export function select(
  field: HeaderField | LineField,
  lineItem: number | null,
  { source, text }: InvoiceField,
): Selection {
  return { field, lineItem, source, text };
}

export function isSelected(
  selection: Selection | null,
  field: HeaderField | LineField,
  lineItem: number | null,
): boolean {
  return selection?.field === field && selection.lineItem === lineItem;
}

export function toMark({ source, text, isAutomatic = false }: Selection): Mark | null {
  return source && { quote: source.quote, text, isAutomatic };
}

/** The value that was read from a cell of a sheet, such as H2. */
export function selectCell(invoice: Invoice, cell: string): Selection | null {
  for (const field of HEADER_FIELDS) {
    if (invoice[field].source?.cell === cell) return select(field, null, invoice[field]);
  }
  for (const item of invoice.line_items) {
    for (const field of LINE_FIELDS) {
      if (item[field].source?.cell === cell) return select(field, item.position, item[field]);
    }
  }
  return null;
}
