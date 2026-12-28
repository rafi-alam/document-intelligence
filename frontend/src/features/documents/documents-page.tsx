"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { isBusy, useDocuments } from "@/api/queries";
import type { FoundDocument } from "@/api/types";
import { Button } from "@/components/button";
import { SelectField } from "@/components/fields";
import { Card, PageTitle, TableBox } from "@/components/layout";
import { ErrorNotice, QueryState } from "@/components/notice";
import { Pagination } from "@/components/pagination";
import { DocumentTag } from "@/components/tag";
import { formatAmount, formatDay, plural } from "@/format/values";
import { fileKind } from "@/format/words";

import { FILTER_CLASS, INVOICE_FILTERS, InvoiceFilterFields } from "./filter-fields";
import { RestartButton } from "./restart-button";
import { useFilters } from "./use-filters";

const PAGE_SIZE = 20;
const FILTERS = ["status", "file_type", ...INVOICE_FILTERS] as const;

const STATUSES = [
  ["", "Any"],
  ["completed", "Processed"],
  ["needs_review", "Needs review"],
  ["failed", "Failed"],
  ["processing", "In progress"],
  ["queued", "Waiting"],
] as const;
const FILE_TYPES = [
  ["", "Any"],
  ["pdf", "PDF"],
  ["image", "Image"],
  ["spreadsheet", "Excel"],
  ["csv", "CSV"],
] as const;

export function DocumentsPage() {
  const router = useRouter();
  const { values, page, change } = useFilters(FILTERS);
  const documents = useDocuments({ ...values, page, page_size: PAGE_SIZE });
  const isFiltered = FILTERS.some((name) => values[name]);
  return (
    <>
      <PageTitle>Documents</PageTitle>
      <Card>
        <form
          aria-label="Filters"
          onSubmit={(event) => event.preventDefault()}
          className="grid grid-cols-2 items-end gap-3 lg:grid-cols-4"
        >
          <SelectField
            label="Processing"
            options={STATUSES}
            value={values.status ?? ""}
            className={FILTER_CLASS}
            onChange={(event) => change({ status: event.target.value })}
          />
          <SelectField
            label="File type"
            options={FILE_TYPES}
            value={values.file_type ?? ""}
            className={FILTER_CLASS}
            onChange={(event) => change({ file_type: event.target.value })}
          />
          <InvoiceFilterFields values={values} onChange={change} />
          <Button
            look="secondary"
            disabled={!isFiltered}
            onClick={() => router.replace("/documents")}
          >
            Clear
          </Button>
        </form>
      </Card>
      {documents.error && documents.data && <ErrorNotice error={documents.error} />}
      {documents.data ? (
        <>
          {documents.data.items.length > 0 && <DocumentTable documents={documents.data.items} />}
          {documents.data.total === 0 && isFiltered && <p>No document fits these filters.</p>}
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={documents.data.total}
            noun="document"
            onChange={(next) => {
              change({ page: String(next) });
              window.scrollTo({ top: 0 });
            }}
          />
        </>
      ) : (
        <QueryState query={documents} />
      )}
    </>
  );
}

function DocumentTable({ documents }: { documents: FoundDocument[] }) {
  return (
    <TableBox label="Documents">
      <table className="w-full min-w-[940px] table-fixed text-left">
        <thead>
          <tr>
            <th className="w-[22%]">File</th>
            <th className="w-[21%]">Supplier</th>
            <th className="w-[15%]">Invoice number</th>
            <th className="w-[12%]">Date</th>
            <th className="w-[16%] text-right">Total</th>
            <th className="w-[14%]">Status</th>
          </tr>
        </thead>
        <tbody>
          {documents.map((document) => (
            <DocumentRow key={document.id} document={document} />
          ))}
        </tbody>
      </table>
    </TableBox>
  );
}

function DocumentRow({ document }: { document: FoundDocument }) {
  const { only, count } = document.invoices;
  const pages = document.page_count;
  const noun =
    document.file_type === "spreadsheet" || document.file_type === "csv" ? "part" : "page";
  return (
    <tr>
      <th scope="row" className="font-normal">
        <Link
          href={`/documents/${document.id}`}
          className="font-semibold wrap-anywhere underline underline-offset-2"
        >
          {document.original_filename}
        </Link>
        <div className="text-[13px] text-muted">
          {fileKind(document)}
          {pages !== null && `, ${plural(pages, noun)}`}
        </div>
      </th>
      {only ? (
        <>
          <td className="wrap-anywhere">{only.supplier_name ?? <None />}</td>
          <td className="wrap-anywhere">{only.invoice_number ?? <None />}</td>
          <td>{only.invoice_date ? formatDay(only.invoice_date, "short") : <None />}</td>
          <td className="text-right">
            {only.total === null ? <None /> : `${formatAmount(only.total)} ${only.currency ?? ""}`}
          </td>
        </>
      ) : (
        <td colSpan={4} className="text-muted">
          {describeWithoutValues(document, count)}
        </td>
      )}
      <td>
        <DocumentTag document={document} />
        {document.status === "failed" && <RestartButton documentId={document.id} look="text" />}
      </td>
    </tr>
  );
}

function describeWithoutValues(document: FoundDocument, count: number): string {
  if (document.status === "failed") return document.error_message ?? "Processing failed.";
  if (count > 1) return plural(count, "invoice");
  return isBusy(document.status) ? "" : "No invoice found";
}

function None() {
  return <span className="text-muted">Not found</span>;
}
