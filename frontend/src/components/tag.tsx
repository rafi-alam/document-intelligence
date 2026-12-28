import type { ListedDocument, ValidationStatus } from "@/api/types";

import { Icon, type IconName } from "./icons";

export type Tone = "good" | "warn" | "error" | "busy" | "plain";

const TONES: Record<Tone, [className: string, icon: IconName | null]> = {
  good: ["bg-brand-soft text-brand", "check"],
  warn: ["bg-warn-soft text-warn", "attention"],
  error: ["bg-error-soft text-error", "cross"],
  busy: ["bg-busy-soft text-busy", "clock"],
  plain: ["bg-busy-soft text-busy", null],
};

/** Says a state in words, with a color and an icon beside them. */
export function Tag({ tone, children }: { tone: Tone; children: string }) {
  const [className, icon] = TONES[tone];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md py-[3px] pr-2.5 pl-2 text-[13px] font-semibold whitespace-nowrap ${className}`}
    >
      {icon && <Icon name={icon} />}
      {children}
    </span>
  );
}

const OUTCOMES: Record<ValidationStatus, [Tone, string]> = {
  valid: ["good", "Valid"],
  needs_review: ["warn", "Check"],
  invalid: ["error", "Error"],
};

/** One word for where a document stands: its processing, and then what the checks said. */
export function DocumentTag({ document }: { document: ListedDocument }) {
  const { status, invoices } = document;
  if (status === "failed") return <Tag tone="error">Failed</Tag>;
  if (status !== "completed" && status !== "needs_review")
    return <Tag tone="busy">In progress</Tag>;
  if (invoices.validation_status && invoices.validation_status !== "valid") {
    const [tone, text] = OUTCOMES[invoices.validation_status];
    return <Tag tone={tone}>{text}</Tag>;
  }
  // The invoices are fine, or there are none, but the text itself was hard to read.
  if (status === "needs_review") return <Tag tone="warn">Check</Tag>;
  return <Tag tone="good">{invoices.count ? "Valid" : "Processed"}</Tag>;
}
