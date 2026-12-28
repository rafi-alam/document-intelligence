"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { isBusy, useDocument, useInvoice, useValidation, useVerificationsOf } from "@/api/queries";
import type { DocumentDetail, Invoice } from "@/api/types";
import { ArrowButton } from "@/components/button";
import { BOX, Card, ProgressBar, SectionTitle } from "@/components/layout";
import { Notice, QueryState } from "@/components/notice";
import { useDocumentId } from "@/features/documents/document-frame";
import { describeProgress } from "@/features/documents/progress";
import { RestartButton } from "@/features/documents/restart-button";
import { useCanEdit } from "@/features/session/user";
import { formatCount } from "@/format/values";
import { HEADER_FIELDS } from "@/format/words";

import { AcceptedList } from "./accepted-list";
import { DocumentViewer } from "./document-viewer";
import { InvoiceFields } from "./invoice-fields";
import { LineItems } from "./line-items";
import { ProblemPanel, Strip } from "./problem-panel";
import { select, selectCell, type Selection } from "./selection";
import { SheetView } from "./sheet-view";
import { describeQuestions, groupFindings, isQuestion, toMatch, toRows } from "./value-rows";

export function ReviewPage() {
  const documentId = useDocumentId();
  // DocumentFrame shows this page only once the document is there.
  const { data: document } = useDocument(documentId);
  return document ? <Review document={document} /> : null;
}

export function useInvoicePosition(): number {
  return Math.max(1, Math.trunc(Number(useSearchParams().get("invoice"))) || 1);
}

/** What the person chose, which counts only as long as the same invoice is open. */
interface Choice {
  position: number;
  selection?: Selection;
  /** In a sheet, where the value is known only once the invoice of the row is loaded. */
  cell?: string | null;
  pageNumber?: number;
}

function Review({ document }: { document: DocumentDetail }) {
  const router = useRouter();
  const position = useInvoicePosition();
  const invoices = useInvoice(document.id, position);
  const invoice = invoices.data?.items[0];
  const count = invoices.data?.total ?? 0;
  const review = useInvoiceReview(document, invoice);
  const [latest, setChoice] = useState<Choice>({ position });
  const choice: Choice = latest.position === position ? latest : { position };

  // The next invoice may still be loading while its row is already chosen.
  const isLoaded = invoice?.position === position;
  const chosen =
    choice.selection ?? (isLoaded && choice.cell ? selectCell(invoice, choice.cell) : null);
  const selection = chosen ?? (isLoaded ? firstProblem(invoice, review) : null);
  const pageNumber =
    choice.pageNumber ??
    selection?.source?.page_number ??
    (invoice && isLoaded ? firstPage(invoice) : 1);

  const open = (next: number) => router.replace(`/documents/${document.id}?invoice=${next}`);
  const onSelect = (next: Selection) =>
    setChoice({
      position,
      selection: next,
      pageNumber: next.source?.page_number ?? pageNumber,
    });
  const onPageChange = (next: number) => setChoice({ ...choice, pageNumber: next });

  const heading = invoice && (isTable(document) || count > 1) && (
    <InvoiceHeading
      title={invoice.invoice_number.value ?? `Invoice ${invoice.position}`}
      position={position}
      count={count}
      onChange={open}
    />
  );
  const values = (
    <>
      {!invoices.data && <QueryState query={invoices} />}
      {invoices.data && !invoice && <NoInvoice document={document} />}
      {invoice && (
        <InvoicePanel
          // Forms that are open belong to one invoice.
          key={invoice.id}
          document={document}
          invoice={invoice}
          selection={selection}
          review={review}
          onSelect={onSelect}
        />
      )}
    </>
  );

  if (isTable(document) && document.page_count !== null) {
    return (
      <>
        <StatusNotice document={document} hasInvoice={invoice !== undefined} />
        <SheetView
          document={document}
          pageNumber={pageNumber}
          position={position}
          cell={selection?.source?.cell ?? null}
          onPageChange={onPageChange}
          onSelect={(next, cell) => {
            setChoice({ position: next, cell, pageNumber });
            if (next !== position) open(next);
          }}
        />
        <div className="flex min-w-0 flex-col gap-3.5">
          {heading}
          {values}
        </div>
      </>
    );
  }
  return (
    <>
      <StatusNotice document={document} hasInvoice={invoice !== undefined} />
      {heading}
      <div className="grid items-start gap-8 xl:grid-cols-2">
        {document.page_count !== null || document.status === "failed" ? (
          <DocumentViewer
            document={document}
            pageNumber={pageNumber}
            selection={selection}
            hasValues={invoice !== undefined}
            onPageChange={onPageChange}
          />
        ) : (
          <div />
        )}
        <div className="flex min-w-0 flex-col gap-3.5">{values}</div>
      </div>
    </>
  );
}

function isTable({ file_type: type }: DocumentDetail): boolean {
  return type === "spreadsheet" || type === "csv";
}

/** An invoice further on in the file starts on its own page. */
function firstPage(invoice: Invoice): number {
  const pages = HEADER_FIELDS.flatMap((field) => invoice[field].source?.page_number ?? []);
  return pages.length > 0 ? Math.min(...pages) : 1;
}

/** What the checks and the other documents say about one invoice. */
function useInvoiceReview(document: DocumentDetail, invoice: Invoice | undefined) {
  const isSettled = !isBusy(document.status);
  const query = useValidation(
    document.id,
    invoice?.position ?? 1,
    isSettled && invoice !== undefined,
  );
  const verifications = useVerificationsOf(document.id, invoice?.id).data?.items;
  // While the checks run again, the last outcome no longer fits the values.
  const validation =
    (isSettled && query.data?.items.find((item) => item.invoice.invoice_id === invoice?.id)) ||
    null;
  const matches = verifications?.map((item) => toMatch(item, document.id)) ?? [];
  const findings = validation?.findings.filter((finding) => finding.verification_id) ?? [];
  const about = findings.find(({ acceptance }) => !acceptance) ?? findings[0];
  // With several copies, the one with a problem is the one to look at.
  const shown =
    matches.find(({ verificationId }) => verificationId === about?.verification_id) ??
    matches[0] ??
    null;
  const beside = isTable(document) ? shown : null;
  const rows = invoice ? toRows({ invoice, validation, matches, shown: beside }) : [];
  return { query, validation, matches, beside, rows, hasNoMatch: verifications?.length === 0 };
}
type InvoiceReview = ReturnType<typeof useInvoiceReview>;

function firstProblem(invoice: Invoice, { rows }: InvoiceReview): Selection | null {
  const problem = rows.find(({ isOpen, field }) => isOpen && invoice[field].source);
  if (!problem) return null;
  return { ...select(problem.field, null, invoice[problem.field]), isAutomatic: true };
}

function StatusNotice({ document, hasInvoice }: { document: DocumentDetail; hasInvoice: boolean }) {
  if (document.status === "failed") {
    return (
      <Notice tone="error">
        <span className="font-semibold">
          {document.error_message ?? "This file could not be processed."}
        </span>
      </Notice>
    );
  }
  // With an invoice, its list of values says so.
  if (!isBusy(document.status) || hasInvoice) return null;
  return (
    <div className={`${BOX} overflow-hidden`}>
      <ProgressStrip document={document} />
    </div>
  );
}

function ProgressStrip({ document }: { document: DocumentDetail }) {
  const { step, text, share } = describeProgress(document);
  return (
    <div
      role="status"
      className="flex min-h-17 flex-col justify-center gap-2 border-b border-line bg-brand-soft px-4 py-3 font-semibold text-brand"
    >
      {step}: {text}
      {share !== null && <ProgressBar share={share} label={step} />}
    </div>
  );
}

function NoInvoice({ document }: { document: DocumentDetail }) {
  if (document.status === "failed" || isBusy(document.status)) return null;
  if (document.extraction) {
    return (
      <Card>
        <SectionTitle>No invoice was found in this document</SectionTitle>
        <p className="mt-1.5">
          {isTable(document)
            ? "The rows above are what was read from the file."
            : "Look at the original and its text. If the text is poor, a better scan helps."}
        </p>
      </Card>
    );
  }
  return (
    <Card className="flex flex-col items-start gap-3">
      <SectionTitle>Only the text was read</SectionTitle>
      <p>
        Nobody has looked for invoices in this document yet. For that, the language model needs its
        key in the .env file.
      </p>
      <RestartButton documentId={document.id} action="extraction">
        Find invoices
      </RestartButton>
    </Card>
  );
}

interface InvoiceHeadingProps {
  title: string;
  position: number;
  count: number;
  onChange: (position: number) => void;
}

function InvoiceHeading({ title, position, count, onChange }: InvoiceHeadingProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2.5">
      <h2 className="min-w-0 text-[22px] leading-tight font-extrabold tracking-[-0.01em] wrap-anywhere">
        {title}
      </h2>
      {count > 1 && (
        <nav aria-label="Invoices in this document" className="flex items-center gap-2.5">
          <ArrowButton
            direction="left"
            aria-label="Previous invoice"
            disabled={position <= 1}
            onClick={() => onChange(position - 1)}
          />
          <span className="font-semibold">
            Invoice {formatCount(position)} of {formatCount(count)}
          </span>
          <ArrowButton
            direction="right"
            aria-label="Next invoice"
            disabled={position >= count}
            onClick={() => onChange(position + 1)}
          />
        </nav>
      )}
    </div>
  );
}

interface InvoicePanelProps {
  document: DocumentDetail;
  invoice: Invoice;
  selection: Selection | null;
  review: InvoiceReview;
  onSelect: (selection: Selection) => void;
}

function InvoicePanel({ document, invoice, selection, review, onSelect }: InvoicePanelProps) {
  const { query, validation, matches, beside, rows, hasNoMatch } = review;
  const isSheet = isTable(document);
  const canChange = useCanEdit() && !isBusy(document.status) && document.status !== "failed";
  const findings = validation?.findings.filter((finding) => finding.requires_review) ?? [];
  const open = findings.filter((finding) => !finding.acceptance);
  const accepted = findings.filter((finding) => finding.acceptance);
  const questions = describeQuestions(rows);
  const changes = { canChange, matches };

  return (
    <>
      {query.error && !validation && <QueryState query={query} />}
      <section aria-label="Values" className={`${BOX} overflow-hidden`}>
        {isBusy(document.status) && <ProgressStrip document={document} />}
        {groupFindings(open.filter((finding) => !isQuestion(finding))).map((group) => (
          <ProblemPanel key={group[0].id} invoice={invoice} findings={group} {...changes} />
        ))}
        {questions && <Strip tone="warn" title={questions} />}
        {validation && open.length === 0 && !questions && accepted.length === 0 && (
          <Strip
            tone="good"
            title={`All checks passed${isSheet && hasNoMatch ? ". This invoice is in no other document." : ""}`}
          />
        )}
        <AcceptedList
          invoiceId={invoice.id}
          findings={accepted}
          hasOpen={open.length > 0 || questions !== ""}
          {...changes}
        />
        <InvoiceFields
          invoice={invoice}
          rows={rows}
          title={isSheet ? "In this list" : "In this document"}
          match={beside}
          canChange={canChange}
          selection={selection}
          onSelect={onSelect}
        />
      </section>
      {invoice.line_items.length > 0 && (
        <LineItems
          invoice={invoice}
          findings={open}
          canChange={canChange}
          selection={selection}
          onSelect={onSelect}
        />
      )}
      <p className="text-muted">
        {invoice.line_items.length === 0 &&
          (isSheet ? "This list has no line items. " : "The document shows no line items. ")}
        What was read from the {isSheet ? "file" : "document"} is always kept.
      </p>
    </>
  );
}
