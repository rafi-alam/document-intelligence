"use client";

import { useEffect, useRef, useState } from "react";

import { SelectField, TextField } from "@/components/fields";

export const INVOICE_FILTERS = [
  "supplier",
  "invoice_number",
  "date_from",
  "date_to",
  "validation_status",
] as const;
type InvoiceFilter = (typeof INVOICE_FILTERS)[number];

export const FILTER_CLASS = "min-w-0 text-[13px]";
const TYPING_PAUSE = 350;

const OUTCOMES = [
  ["", "Any"],
  ["valid", "Valid"],
  ["needs_review", "Check"],
  ["invalid", "Error"],
] as const;

interface FilterInputProps {
  label: string;
  type?: "text" | "date";
  value: string;
  onChange: (value: string) => void;
}

/** Waits until the person stops typing before it searches. */
function FilterInput({ label, type = "text", value, onChange }: FilterInputProps) {
  const [typed, setTyped] = useState(value);
  const [known, setKnown] = useState(value);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  // The address changed from outside, for example with the back button or with Clear.
  if (known !== value) {
    setKnown(value);
    setTyped(value);
  }
  useEffect(() => () => clearTimeout(timer.current), []);
  return (
    <TextField
      label={label}
      type={type}
      value={typed}
      placeholder={type === "text" ? "Any part" : undefined}
      maxLength={type === "text" ? 200 : undefined}
      className={FILTER_CLASS}
      onChange={(event) => {
        const text = event.target.value;
        setTyped(text);
        clearTimeout(timer.current);
        timer.current = setTimeout(() => onChange(text), TYPING_PAUSE);
      }}
    />
  );
}

interface InvoiceFilterFieldsProps {
  values: Partial<Record<InvoiceFilter, string>>;
  onChange: (changes: Partial<Record<InvoiceFilter, string>>) => void;
}

/** The filters that the list of documents and both kinds of search share. */
export function InvoiceFilterFields({ values, onChange }: InvoiceFilterFieldsProps) {
  return (
    <>
      <FilterInput
        label="Supplier"
        value={values.supplier ?? ""}
        onChange={(supplier) => onChange({ supplier })}
      />
      <FilterInput
        label="Invoice number"
        value={values.invoice_number ?? ""}
        onChange={(invoice_number) => onChange({ invoice_number })}
      />
      <FilterInput
        label="Invoice date from"
        type="date"
        value={values.date_from ?? ""}
        onChange={(date_from) => onChange({ date_from })}
      />
      <FilterInput
        label="To"
        type="date"
        value={values.date_to ?? ""}
        onChange={(date_to) => onChange({ date_to })}
      />
      <SelectField
        label="Result of checks"
        options={OUTCOMES}
        value={values.validation_status ?? ""}
        className={FILTER_CLASS}
        onChange={(event) => onChange({ validation_status: event.target.value })}
      />
    </>
  );
}
