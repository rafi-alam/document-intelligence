import { INPUT_CLASS } from "@/components/fields";
import { fieldLabel, type HeaderField, type LineField } from "@/format/words";

import { kindOf } from "./values";

interface ValueInputProps {
  field: HeaderField | LineField;
  value: string;
  onChange: (value: string) => void;
  problem?: string;
  label?: string;
  autoFocus?: boolean;
  className?: string;
}

/** A box that fits the kind of value: a calendar for dates, digits for amounts. */
export function ValueInput(props: ValueInputProps) {
  const { field, value, onChange, problem, label, autoFocus, className = "" } = props;
  const kind = kindOf(field);
  const isNumber = kind === "amount" || kind === "quantity";
  const input = (
    <input
      type={kind === "day" ? "date" : "text"}
      inputMode={isNumber ? "decimal" : undefined}
      min={kind === "day" ? "1970-01-01" : undefined}
      max={kind === "day" ? "2100-12-31" : undefined}
      maxLength={kind === "currency" ? 3 : field === "invoice_number" ? 128 : 2000}
      value={value}
      autoFocus={autoFocus}
      aria-invalid={problem ? true : undefined}
      onChange={(event) => onChange(event.target.value)}
      className={INPUT_CLASS}
    />
  );
  return (
    <label className={`flex min-w-0 flex-col gap-1.5 text-sm font-semibold ${className}`}>
      {label ?? fieldLabel(field)}
      {input}
    </label>
  );
}
