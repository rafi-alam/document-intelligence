"use client";

import type { InvoiceField } from "@/api/types";
import { fieldLabel, type HeaderField, type LineField } from "@/format/words";

import { isSelected, select, type Selection } from "./selection";
import { displayValue } from "./values";

interface ValueButtonProps {
  field: HeaderField | LineField;
  lineItem?: number;
  value: InvoiceField;
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
  className?: string;
}

/** A value that shows its place in the document when it is chosen. */
export function ValueButton(props: ValueButtonProps) {
  const { field, lineItem = null, value, selection, onSelect, className = "" } = props;
  const isChosen = isSelected(selection, field, lineItem);
  const isDoubtful = value.state === "uncertain" || value.state === "unreadable";
  return (
    <button
      type="button"
      aria-pressed={isChosen}
      title={`Find the ${fieldLabel(field).toLowerCase()} in the document`}
      onClick={() => onSelect(select(field, lineItem, value))}
      className={`min-h-11 rounded px-1.5 wrap-anywhere underline decoration-line-strong underline-offset-3 hover:decoration-ink ${
        isChosen ? "bg-mark" : isDoubtful ? "bg-warn-soft" : ""
      } ${value.value === null ? "text-muted" : ""} ${className}`}
    >
      {displayValue(field, value.value)}
    </button>
  );
}
