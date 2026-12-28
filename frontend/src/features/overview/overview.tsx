"use client";

import Link from "next/link";

import { useDocuments, useStatistics } from "@/api/queries";
import type { FoundDocument, Statistics } from "@/api/types";
import { ButtonLink } from "@/components/button";
import { Card, PageTitle, RowList, SectionTitle } from "@/components/layout";
import { QueryState } from "@/components/notice";
import { DocumentTag } from "@/components/tag";
import { useCanEdit } from "@/features/session/user";
import { describeOutcome } from "@/features/upload/upload-row";
import { formatCount, formatSeconds, plural } from "@/format/values";

const SHOWN = 5;

export function Overview() {
  const statistics = useStatistics();
  if (!statistics.data) return <QueryState query={statistics} />;
  const { documents, invoices, average_seconds: seconds } = statistics.data;
  if (documents.total === 0) return <FirstUpload />;
  const waiting = documents.by_status.needs_review ?? 0;
  return (
    <>
      <PageTitle>
        {waiting
          ? `${plural(waiting, "document")} ${waiting === 1 ? "needs" : "need"} your check`
          : "Nothing needs your check"}
      </PageTitle>
      <StatusCard documents={documents} />
      <div className="flex flex-wrap items-start gap-8">
        <div className="min-w-0 flex-[999_1_min(560px,100%)]">
          {waiting > 0 && <CheckFirst total={waiting} />}
          {waiting === 0 && (
            <p className="text-muted">
              Documents with a mistake, or with values that could not be read with certainty, are
              listed here.
            </p>
          )}
        </div>
        <div className="flex flex-[1_1_300px] flex-col gap-5">
          <Card>
            <SectionTitle>Invoices</SectionTitle>
            <Facts
              facts={[
                ["Found in documents", formatCount(invoices.total)],
                ["Valid", formatCount(invoices.by_validation_status.valid ?? 0)],
                ["Need a check", formatCount(invoices.by_validation_status.needs_review ?? 0)],
                ["With an error", formatCount(invoices.by_validation_status.invalid ?? 0)],
              ]}
            />
          </Card>
          <Card>
            <SectionTitle>Average time per document</SectionTitle>
            <Facts
              facts={[
                ["Reading the text", formatSeconds(seconds.text_extraction ?? null)],
                ["Finding the invoices", formatSeconds(seconds.invoice_extraction ?? null)],
                ["Checking the amounts", formatSeconds(seconds.validation ?? null)],
              ]}
            />
          </Card>
        </div>
      </div>
    </>
  );
}

function FirstUpload() {
  const canEdit = useCanEdit();
  return (
    <>
      <PageTitle>No documents yet</PageTitle>
      <Card className="flex flex-col items-start gap-4">
        <p>
          Upload an invoice, a receipt or an Excel list. The invoices in it are read and checked.
        </p>
        {canEdit && <ButtonLink href="/upload">Upload files</ButtonLink>}
      </Card>
    </>
  );
}

function StatusCard({ documents }: { documents: Statistics["documents"] }) {
  const count = documents.by_status;
  const parts = [
    { name: "Processed", count: count.completed ?? 0, color: "bg-brand", status: "completed" },
    {
      name: "Needs review",
      count: count.needs_review ?? 0,
      color: "bg-[#e0a21b]",
      status: "needs_review",
    },
    { name: "Failed", count: count.failed ?? 0, color: "bg-error", status: "failed" },
    {
      name: "In progress",
      count: (count.queued ?? 0) + (count.processing ?? 0),
      color: "bg-[#7fa6e8]",
      status: count.processing ? "processing" : "queued",
    },
  ];
  return (
    <section aria-label="Documents by status">
      <Card className="flex flex-col gap-3.5">
        <div aria-hidden="true" className="flex h-3.5 gap-[3px] overflow-hidden rounded">
          {parts
            .filter((part) => part.count > 0)
            .map((part) => (
              // The smallest part stays visible beside thousands of others.
              <div
                key={part.name}
                className={`min-w-1 ${part.color}`}
                style={{ flexGrow: part.count }}
              />
            ))}
        </div>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          <div className="flex flex-col">
            <Big>{documents.total}</Big>
            <span className="text-muted">Documents in total</span>
          </div>
          {parts.map((part) => (
            <Link
              key={part.name}
              href={`/documents?status=${part.status}`}
              className="group flex flex-col"
            >
              <Big>{part.count}</Big>
              <span className="flex items-center gap-2 text-muted group-hover:underline">
                <span aria-hidden="true" className={`size-2.5 rounded-[2px] ${part.color}`} />
                {part.name}
              </span>
            </Link>
          ))}
        </div>
      </Card>
    </section>
  );
}

function Big({ children }: { children: number }) {
  return <span className="text-[28px] leading-[1.2] font-bold">{formatCount(children)}</span>;
}

/** Errors before doubts, and new documents before old ones. */
function CheckFirst({ total }: { total: number }) {
  const status = "needs_review";
  const errors = useDocuments({ status, validation_status: "invalid", page_size: SHOWN });
  const all = useDocuments({ status, page_size: SHOWN * 2 });
  if (!errors.data || !all.data) return <QueryState query={errors.data ? all : errors} />;
  const known = new Set(errors.data.items.map((document) => document.id));
  const rest = all.data.items.filter((document) => !known.has(document.id));
  const shown = [...errors.data.items, ...rest].slice(0, SHOWN);
  return (
    <section className="flex flex-col gap-3">
      <SectionTitle>Check these first</SectionTitle>
      <RowList>
        {shown.map((document) => (
          <CheckRow key={document.id} document={document} />
        ))}
      </RowList>
      {total > shown.length && (
        <Link
          href={`/documents?status=${status}`}
          className="inline-flex min-h-11 items-center self-start font-semibold text-brand underline underline-offset-2"
        >
          Show all {formatCount(total)}
        </Link>
      )}
    </section>
  );
}

function CheckRow({ document }: { document: FoundDocument }) {
  const { count, only } = document.invoices;
  let who = count > 0 ? plural(count, "invoice") : "";
  if (only) who = only.supplier_name ?? "No supplier found";
  return (
    <li className="flex flex-wrap items-center gap-x-5 gap-y-2 px-5 py-4">
      <div className="min-w-0 flex-[1_1_200px]">
        <Link
          href={`/documents/${document.id}`}
          className="font-semibold wrap-anywhere underline underline-offset-2"
        >
          {document.original_filename}
        </Link>
        {who && <div className="text-[13px] text-muted">{who}</div>}
      </div>
      <div className="flex-[2_1_260px]">{describeOutcome(document)}</div>
      <div className="flex-[0_0_120px]">
        <DocumentTag document={document} />
      </div>
    </li>
  );
}

function Facts({ facts }: { facts: [name: string, value: string][] }) {
  return (
    <dl className="divide-y divide-line">
      {facts.map(([name, value]) => (
        <div key={name} className="flex justify-between gap-4 py-2.5">
          <dt className="text-muted">{name}</dt>
          <dd className="font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
