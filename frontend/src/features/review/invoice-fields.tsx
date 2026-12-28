"use client";

import { useState } from "react";

import { useCorrect } from "@/api/queries";
import type { Invoice } from "@/api/types";
import { Button } from "@/components/button";
import { Icon } from "@/components/icons";
import { ErrorNotice } from "@/components/notice";
import { fieldLabel } from "@/format/words";

import { AcceptForm, CorrectFieldForm } from "./change-forms";
import { isSelected, select, type Selection } from "./selection";
import type { Match, Tone, ValueRow } from "./value-rows";
import { displayValue } from "./values";

// The box decides about the layout, not the screen: beside a page it is half as wide.
const WITH_MATCH = {
  row: "@3xl:grid-cols-[130px_minmax(0,1fr)_minmax(0,1.15fr)_minmax(0,1.1fr)_104px]",
  title: "hidden @3xl:block",
  stacked: "@3xl:hidden",
  cell: "@3xl:col-auto",
  details: "@3xl:col-start-4",
  action: "@3xl:col-start-5 @3xl:row-start-1 @3xl:row-span-1",
};
const ALONE = {
  row: "@md:grid-cols-[112px_minmax(0,1.1fr)_minmax(0,1fr)_84px]",
  title: "hidden @md:block",
  stacked: "",
  cell: "@md:col-auto",
  details: "@md:col-start-2",
  action: "@md:col-start-4 @md:row-start-1 @md:row-span-1",
};
type Layout = typeof WITH_MATCH;

const RESULT_TONES: Record<Tone, string> = {
  good: "text-brand",
  warn: "font-semibold text-warn",
  error: "font-semibold text-error",
  plain: "text-muted",
};

interface InvoiceFieldsProps {
  invoice: Invoice;
  rows: ValueRow[];
  /** What the values of this file are called: "In this list". */
  title: string;
  /** Another document whose values get a column of their own. */
  match: Match | null;
  canChange: boolean;
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
}

/** Every value of the invoice with what the checks say about it. Changes happen in the row. */
export function InvoiceFields(props: InvoiceFieldsProps) {
  const { invoice, rows, title, match, canChange, selection, onSelect } = props;
  const layout = match ? WITH_MATCH : ALONE;
  const titles = ["Field", title, ...(match ? [match.filename] : []), "Result"];
  return (
    <div role="table" aria-label="Values of the invoice" className="@container">
      <div role="rowgroup">
        <div
          role="row"
          className={`hidden gap-x-4 border-b border-line px-4 py-2.5 text-[13px] font-semibold text-muted ${layout.row} ${match ? "@3xl:grid" : "@md:grid"}`}
        >
          {titles.map((name) => (
            <span key={name} role="columnheader" className="min-w-0 wrap-anywhere">
              {name}
            </span>
          ))}
          <span role="columnheader">
            <span className="sr-only">Change</span>
          </span>
        </div>
      </div>
      <div role="rowgroup" className="divide-y divide-line">
        {rows.map((row) => (
          <FieldRow
            key={row.field}
            invoice={invoice}
            row={row}
            match={match}
            layout={layout}
            canChange={canChange}
            isChosen={isSelected(selection, row.field, null)}
            onSelect={() => onSelect(select(row.field, null, invoice[row.field]))}
          />
        ))}
      </div>
    </div>
  );
}

interface FieldRowProps {
  invoice: Invoice;
  row: ValueRow;
  match: Match | null;
  layout: Layout;
  canChange: boolean;
  isChosen: boolean;
  onSelect: () => void;
}

function FieldRow(props: FieldRowProps) {
  const { invoice, row, match, layout, canChange, isChosen, onSelect } = props;
  const [mode, setMode] = useState<"idle" | "correct" | "accept">("idle");
  const confirm = useCorrect(invoice.id);
  const { value } = invoice[row.field];
  const label = fieldLabel(row.field);
  // With a column of its own, it is there already.
  const other = row.other?.filename === match?.filename ? null : row.other;
  const matching = match?.values[row.field]?.value ?? null;
  const background = !row.isOpen ? "" : row.tone === "error" ? "bg-error-row" : "bg-warn-row";
  const done = () => setMode("idle");

  function start(next: "correct" | "accept") {
    onSelect();
    setMode(next);
  }

  return (
    <div className={background}>
      <div
        role="row"
        className={`grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 px-4 py-2 @md:py-1 ${layout.row}`}
      >
        <span role="rowheader" className={`col-start-1 text-muted ${layout.cell}`}>
          {label}
        </span>
        <span role="cell" className={`col-start-1 min-w-0 ${layout.cell}`}>
          <button
            type="button"
            aria-pressed={isChosen}
            title={`Find the ${label.toLowerCase()} in the document`}
            onClick={onSelect}
            className={`-mx-2 min-h-11 w-[calc(100%+1rem)] rounded-md px-2 text-left wrap-anywhere ${
              isChosen ? "bg-mark" : "hover:bg-brand/6"
            } ${value === null ? "text-muted" : "font-semibold"}`}
          >
            {displayValue(row.field, value)}
          </button>
        </span>
        {match && (
          <span
            role="cell"
            className={`col-[1/-1] min-w-0 wrap-anywhere ${layout.cell} ${row.isOpen ? "" : "hidden @3xl:block"}`}
          >
            <span className={`text-muted ${layout.stacked}`}>{match.filename}: </span>
            {matching === null ? (
              <span className="text-muted">Not shown</span>
            ) : (
              displayValue(row.field, matching)
            )}
          </span>
        )}
        <span
          role="cell"
          className={`col-[1/-1] min-w-0 text-sm wrap-anywhere ${layout.cell} ${RESULT_TONES[row.tone]} ${
            // On a phone, only what is worth a line.
            row.tone === "good" && match ? "hidden @3xl:block" : ""
          }`}
        >
          {row.result}
        </span>
        {(row.note || other) && (
          <span
            role="cell"
            className={`col-[1/-1] pb-1.5 text-sm wrap-anywhere text-muted ${layout.details}`}
          >
            {other && (
              <span className="block">
                {other.filename}:{" "}
                <span className="text-ink">{displayValue(row.field, other.value)}</span>
              </span>
            )}
            {row.note}
          </span>
        )}
        <span
          role="cell"
          className={`col-start-2 row-span-2 row-start-1 flex items-center justify-end gap-2 ${layout.action}`}
        >
          {canChange && (
            <RowActions
              row={row}
              hasValue={value !== null}
              isConfirming={confirm.isPending}
              onConfirm={() => confirm.mutate({ fields: { [row.field]: value } })}
              onStart={start}
            />
          )}
        </span>
      </div>
      {confirm.error && (
        <div role="row" className="px-4 pb-3">
          <div role="cell">
            <ErrorNotice error={confirm.error} />
          </div>
        </div>
      )}
      {mode !== "idle" && canChange && (
        <div role="row" className="px-4 pt-1 pb-4">
          <div role="cell">
            {mode === "accept" && row.missing ? (
              <AcceptForm invoiceId={invoice.id} findings={[row.missing]} onDone={done} />
            ) : (
              <CorrectFieldForm
                invoice={invoice}
                field={row.field}
                suggestion={row.suggestion}
                onDone={done}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

interface RowActionsProps {
  row: ValueRow;
  hasValue: boolean;
  isConfirming: boolean;
  onConfirm: () => void;
  onStart: (mode: "correct" | "accept") => void;
}

function RowActions({ row, hasValue, isConfirming, onConfirm, onStart }: RowActionsProps) {
  const name = fieldLabel(row.field).toLowerCase();
  const verb = hasValue ? "Correct" : "Enter";
  if (!row.isOpen || (row.isDoubtful && hasValue)) {
    return (
      <>
        {row.isDoubtful && (
          <Button
            look="secondary"
            className="!px-3"
            disabled={isConfirming}
            aria-label={`Confirm ${name}`}
            onClick={onConfirm}
          >
            Confirm
          </Button>
        )}
        <button
          type="button"
          aria-label={`${verb} ${name}`}
          title={`${verb} ${name}`}
          onClick={() => onStart("correct")}
          className="flex size-11 items-center justify-center rounded-lg text-muted hover:bg-page hover:text-ink"
        >
          <Icon name="pencil" size={17} />
        </button>
      </>
    );
  }
  return (
    <>
      <Button
        look="secondary"
        className="!px-3"
        aria-label={`${verb} ${name}`}
        onClick={() => onStart("correct")}
      >
        {verb}
      </Button>
      {row.missing && (
        <Button
          look="text"
          aria-label={`Accept that ${name} is missing`}
          onClick={() => onStart("accept")}
        >
          Accept
        </Button>
      )}
    </>
  );
}
