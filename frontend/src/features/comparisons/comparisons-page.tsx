"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { useDocument, useDocumentComparison, useValidation, useVerifications } from "@/api/queries";
import type { Comparison, Verification } from "@/api/types";
import { Button, ButtonLink } from "@/components/button";
import { SelectField } from "@/components/fields";
import { Icon } from "@/components/icons";
import { Card, SectionTitle, TableBox } from "@/components/layout";
import { QueryState } from "@/components/notice";
import { useDocumentId } from "@/features/documents/document-frame";
import { AcceptForm } from "@/features/review/change-forms";
import { displayValue } from "@/features/review/values";
import { useCanEdit } from "@/features/session/user";
import { formatAmount, formatCount, plural } from "@/format/values";
import { fieldLabel, type HeaderField } from "@/format/words";

import { orient, type Side } from "./orient";

export function ComparisonsPage() {
  const documentId = useDocumentId();
  const parameters = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const verifications = useVerifications(documentId);
  if (!verifications.data) return <QueryState query={verifications} />;

  const { items, total } = verifications.data;
  if (items.length === 0) {
    return (
      <Card>
        <SectionTitle>No other document has the same invoice</SectionTitle>
        <p className="mt-1.5 text-muted">
          Every new document is compared with all earlier ones, by invoice number, supplier, date
          and total. A match will be shown here.
        </p>
      </Card>
    );
  }
  const position = Number(parameters.get("invoice"));
  const chosen =
    items.find((item) => item.id === parameters.get("comparison")) ??
    items.find((item) => orient(item, documentId).here.position === position) ??
    items[0];
  const options = items.map((item) => {
    const { here, there } = orient(item, documentId);
    const own = here.position > 1 || position > 1 ? `Invoice ${here.position} with ` : "";
    return [item.id, `${own}${there.filename}, invoice ${there.position}`] as const;
  });
  return (
    <>
      <div className="flex flex-wrap items-end gap-3">
        <SelectField
          label="Compare with"
          options={options}
          value={chosen.id}
          className="w-full max-w-[420px] text-[13px]"
          onChange={(event) => router.replace(`${path}?comparison=${event.target.value}`)}
        />
        {total > items.length && (
          <p className="text-muted">
            The newest {formatCount(items.length)} of {formatCount(total)} comparisons
          </p>
        )}
      </div>
      <Pair key={chosen.id} verification={chosen} documentId={documentId} />
    </>
  );
}

function Pair({ verification, documentId }: { verification: Verification; documentId: string }) {
  const side = orient(verification, documentId);
  const { here, there } = side;
  // The line_items row already stands for the lines below it.
  const differing = verification.comparisons.filter(
    ({ field, status }) => status === "mismatch" && !field.startsWith("line_items["),
  ).length;
  const isSure = verification.match_status === "matched";
  return (
    <section className="flex flex-col gap-3.5">
      <div>
        <SectionTitle>
          {!isSure
            ? "This may be the same invoice"
            : differing
              ? `Same invoice, but ${plural(differing, "value")} ${differing === 1 ? "differs" : "differ"}`
              : "Same invoice, and the values agree"}
        </SectionTitle>
        <p className="mt-1 text-muted">{describeMatch(verification)}</p>
      </div>
      <TableBox label="Comparison">
        <table className="w-full min-w-[760px] table-fixed text-left">
          <thead>
            <tr>
              <th className="w-[18%]">Field</th>
              <th className="w-[28%]">This document</th>
              <th className="w-[29%] wrap-anywhere">
                <Link
                  href={`/documents/${there.document_id}?invoice=${there.position}`}
                  className="underline underline-offset-2"
                >
                  {there.filename}
                </Link>
                , invoice {there.position}
              </th>
              <th className="w-[25%]">Result</th>
            </tr>
          </thead>
          <tbody>
            {verification.comparisons.map((comparison) => (
              <ComparisonRow key={comparison.field} comparison={comparison} side={side} />
            ))}
          </tbody>
        </table>
      </TableBox>
      <Actions verification={verification} documentId={documentId} position={here.position} />
      <OtherInvoices documentId={documentId} other={there} />
    </section>
  );
}

function describeMatch({ match_criteria: criteria }: Verification): string {
  const same = Object.entries(criteria)
    .filter(([, likeness]) => likeness === "same" || likeness === "similar")
    .map(([field]) => fieldLabel(field).toLowerCase());
  const last = same.pop();
  const list = same.length ? `${same.join(", ")} and ${last}` : last;
  return `${list ? `Matched by ${list}. ` : ""}The file name is never used.`;
}

function ComparisonRow({ comparison, side }: { comparison: Comparison; side: Side }) {
  const { field, status, difference } = comparison;
  const [here, there] = side.isA
    ? [comparison.document_a_value, comparison.document_b_value]
    : [comparison.document_b_value, comparison.document_a_value];
  const isDifferent = status === "mismatch";
  const show = (value: string | null) =>
    value === null ? (
      <span className="text-muted">Not shown</span>
    ) : (
      <span className={isDifferent ? "font-bold" : ""}>
        {displayValue((field.split(".").at(-1) ?? field) as HeaderField, value).replace(
          "line item(s)",
          value.startsWith("1 ") ? "line item" : "line items",
        )}
      </span>
    );
  return (
    <tr>
      <th scope="row" className="font-normal">
        {fieldLabel(field)}
      </th>
      <td className="wrap-anywhere">{show(here)}</td>
      <td className="wrap-anywhere">{show(there)}</td>
      <td>
        {status === "match" && (
          <span className="flex items-center gap-2 text-brand">
            <Icon name="check" />
            Same
          </span>
        )}
        {status === "similar" && (
          <span className="font-semibold text-warn">Written differently</span>
        )}
        {isDifferent && (
          <span className="flex items-center gap-2 font-semibold text-error">
            <Icon name="cross" />
            {difference ? `Differs by ${formatAmount(difference)}` : "Different"}
          </span>
        )}
        {status.startsWith("missing") && <span className="text-muted">Not compared</span>}
      </td>
    </tr>
  );
}

interface ActionsProps {
  verification: Verification;
  documentId: string;
  position: number;
}

function Actions({ verification, documentId, position }: ActionsProps) {
  const canEdit = useCanEdit();
  const status = useDocument(documentId).data?.status;
  const isSettled = status === "completed" || status === "needs_review";
  const [isAccepting, setIsAccepting] = useState(false);
  const validation = useValidation(documentId, position, canEdit && isSettled).data?.items[0];
  const findings =
    validation?.findings.filter(({ verification_id: id }) => id === verification.id) ?? [];
  const open = findings.filter((finding) => finding.requires_review && !finding.acceptance);
  const reason = findings.find((finding) => finding.acceptance)?.acceptance?.reason;

  if (!canEdit || !isSettled || !validation) return null;
  if (open.length === 0) {
    return reason ? <p>Accepted for this document: “{reason}”</p> : null;
  }
  if (isAccepting) {
    return (
      <Card>
        <AcceptForm
          invoiceId={validation.invoice.invoice_id}
          findings={open}
          onDone={() => setIsAccepting(false)}
        />
      </Card>
    );
  }
  return (
    <div className="flex flex-wrap gap-2.5">
      <ButtonLink href={`/documents/${documentId}?invoice=${position}`}>
        Correct this document’s values
      </ButtonLink>
      <Button look="secondary" onClick={() => setIsAccepting(true)}>
        {verification.match_status === "matched" ? "Accept the differences" : "Accept as it is"}
      </Button>
    </div>
  );
}

/** What the two files have in common beyond this one invoice, such as rows missing in a list. */
function OtherInvoices({ documentId, other }: { documentId: string; other: Side["there"] }) {
  const { data } = useDocumentComparison(documentId, other.document_id);
  if (!data || (data.only_in_a.total === 0 && data.only_in_b.total === 0)) return null;
  const groups = [
    ["Only in this document", data.only_in_a],
    [`Only in ${other.filename}`, data.only_in_b],
  ] as const;
  return (
    <Card className="mt-4 grid gap-5 sm:grid-cols-2">
      {groups.map(([title, { total, items }]) => (
        <div key={title} className="min-w-0">
          <h3 className="font-bold wrap-anywhere">{title}</h3>
          <p className="text-muted">{total ? plural(total, "invoice") : "Nothing"}</p>
          <ul className="mt-1.5 max-h-60 overflow-y-auto">
            {items.map((item) => (
              <li key={item.invoice_id} className="wrap-anywhere">
                <Link
                  href={`/documents/${item.document_id}?invoice=${item.position}`}
                  className="underline underline-offset-2"
                >
                  {item.invoice_number ?? `Invoice ${item.position}`}
                </Link>
                {item.supplier_name && `, ${item.supplier_name}`}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </Card>
  );
}
