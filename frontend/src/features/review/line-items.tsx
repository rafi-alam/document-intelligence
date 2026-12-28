"use client";

import { Fragment, useState } from "react";

import type { Finding, Invoice } from "@/api/types";
import { Icon } from "@/components/icons";
import { TableBox } from "@/components/layout";
import { fieldLabel, LINE_FIELDS } from "@/format/words";

import { CorrectLineForm } from "./change-forms";
import type { Selection } from "./selection";
import { ValueButton } from "./value-button";

interface LineItemsProps {
  invoice: Invoice;
  /** Findings that nobody accepted. Those about a line item give it a color. */
  findings: Finding[];
  canChange: boolean;
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
}

export function LineItems(props: LineItemsProps) {
  const { invoice, findings, canChange, selection, onSelect } = props;
  const [edited, setEdited] = useState<number | null>(null);
  // Most invoices have no tax on each line, and an empty column only takes room.
  const fields = LINE_FIELDS.filter(
    (field) => field !== "tax" || invoice.line_items.some(({ tax }) => tax.value !== null),
  );
  return (
    <TableBox label="Line items">
      <table className="w-full min-w-[500px]">
        <thead>
          <tr>
            {fields.map((field) => (
              <th
                key={field}
                scope="col"
                className={field === "description" ? "w-[40%] text-left" : "text-right"}
              >
                {field === "description" ? "Line item" : fieldLabel(field)}
              </th>
            ))}
            {canChange && (
              <th scope="col">
                <span className="sr-only">Change</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {invoice.line_items.map((item) => {
            const isWrong = findings.some((finding) => finding.line_item === item.position);
            return (
              <Fragment key={item.position}>
                <tr className={isWrong ? "bg-error-row" : ""}>
                  {fields.map((field) => (
                    <td
                      key={field}
                      className={`!px-2.5 !py-0.5 !align-middle ${field === "description" ? "text-left" : "text-right"}`}
                    >
                      <ValueButton
                        field={field}
                        lineItem={item.position}
                        value={item[field]}
                        selection={selection}
                        onSelect={onSelect}
                        className={
                          field === "description" ? "text-left" : "text-right whitespace-nowrap"
                        }
                      />
                    </td>
                  ))}
                  {canChange && (
                    <td className="w-12 !px-1 !py-0.5 !align-middle">
                      <button
                        type="button"
                        aria-label={`Correct line item ${item.position}`}
                        title={`Correct line item ${item.position}`}
                        onClick={() => setEdited(item.position)}
                        className="flex size-11 items-center justify-center rounded-lg text-muted hover:bg-page hover:text-ink"
                      >
                        <Icon name="pencil" size={17} />
                      </button>
                    </td>
                  )}
                </tr>
                {canChange && edited === item.position && (
                  <tr className={isWrong ? "bg-error-row" : ""}>
                    <td colSpan={fields.length + 1} className="!pt-1 !pb-4">
                      <CorrectLineForm
                        invoice={invoice}
                        item={item}
                        onDone={() => setEdited(null)}
                      />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </TableBox>
  );
}
