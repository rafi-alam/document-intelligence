"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import type { Finding, Invoice } from "@/api/types";
import { Button } from "@/components/button";
import { Icon } from "@/components/icons";
import { readable } from "@/format/words";

import { AcceptForm } from "./change-forms";
import { groupTitle, isExplainedInRow, type Match } from "./value-rows";

const TONES = {
  good: ["bg-brand-soft text-brand", "check", ""],
  warn: ["bg-warn-soft", "attention", "text-warn"],
  error: ["bg-error-soft", "cross", "text-error"],
} as const;

interface StripProps {
  tone: keyof typeof TONES;
  title: string;
  actions?: ReactNode;
  children?: ReactNode;
}

/** A line across the top of the list of values, which says how the invoice stands. */
export function Strip({ tone, title, actions, children }: StripProps) {
  const [className, icon, iconClass] = TONES[tone];
  return (
    <section
      aria-label={title}
      className={`flex flex-col gap-3 border-b border-line px-4 py-3 ${className}`}
    >
      <div className="flex min-h-11 flex-wrap items-center justify-between gap-x-4 gap-y-2.5">
        <h2 className="flex min-w-0 items-center gap-2.5 text-[17px] leading-snug font-bold wrap-anywhere">
          <Icon name={icon} size={16} className={iconClass} />
          {title}
        </h2>
        {actions && <div className="flex flex-wrap items-center gap-x-4 gap-y-2">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

interface ProblemPanelProps {
  invoice: Invoice;
  /** At least one. Several belong together, such as all from one comparison. */
  findings: Finding[];
  matches: Match[];
  canChange: boolean;
}

export function ProblemPanel({ invoice, findings, matches, canChange }: ProblemPanelProps) {
  const [isAccepting, setIsAccepting] = useState(false);
  const verificationId = findings[0].verification_id;
  const details = findings.filter((finding) => !isExplainedInRow(finding));
  return (
    <Strip
      tone={findings.some(({ severity }) => severity === "error") ? "error" : "warn"}
      title={groupTitle(findings, matches)}
      actions={
        <>
          {verificationId && (
            <Link
              href={`/documents/${invoice.document_id}/comparisons?invoice=${invoice.position}&comparison=${verificationId}`}
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
            >
              Compare side by side
            </Link>
          )}
          {canChange && !isAccepting && (
            <Button look="secondary" onClick={() => setIsAccepting(true)}>
              Accept as it is
            </Button>
          )}
        </>
      }
    >
      {details.length > 0 && (
        <div className="-mt-1 flex flex-col gap-1 wrap-anywhere">
          {details.map((finding) => (
            <p key={finding.id}>{readable(finding.description)}</p>
          ))}
        </div>
      )}
      {isAccepting && (
        <AcceptForm
          invoiceId={invoice.id}
          findings={findings}
          onDone={() => setIsAccepting(false)}
        />
      )}
    </Strip>
  );
}
