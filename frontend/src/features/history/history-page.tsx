"use client";

import { useState } from "react";

import { useCorrections, useDocument, useHistory } from "@/api/queries";
import type { Correction, DocumentEvent } from "@/api/types";
import { SectionTitle, TableBox } from "@/components/layout";
import { QueryState } from "@/components/notice";
import { Pagination } from "@/components/pagination";
import { useDocumentId } from "@/features/documents/document-frame";
import { displayValue } from "@/features/review/values";
import { formatMoment, formatMomentDay, formatTime } from "@/format/values";
import { fieldLabel, readable, type HeaderField } from "@/format/words";

const PAGE_SIZE = 20;

export function HistoryPage() {
  const documentId = useDocumentId();
  const [page, setPage] = useState(1);
  const corrections = useCorrections(documentId, page);
  const history = useHistory(documentId);
  const hasSeveral = (useDocument(documentId).data?.invoices.count ?? 0) > 1;
  return (
    <>
      <section className="flex flex-col gap-3">
        <SectionTitle>Corrections</SectionTitle>
        {corrections.data ? (
          <>
            {corrections.data.total === 0 ? (
              <p className="text-muted">Nobody has corrected a value in this document.</p>
            ) : (
              <CorrectionTable corrections={corrections.data.items} hasSeveral={hasSeveral} />
            )}
            {corrections.data.total > PAGE_SIZE && (
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                total={corrections.data.total}
                noun="correction"
                onChange={setPage}
              />
            )}
            {corrections.data.total > 0 && (
              <p className="text-muted">The value read from the document is always kept.</p>
            )}
          </>
        ) : (
          <QueryState query={corrections} />
        )}
      </section>
      {history.data ? <Events events={history.data} /> : <QueryState query={history} />}
    </>
  );
}

interface CorrectionTableProps {
  corrections: Correction[];
  hasSeveral: boolean;
}

function CorrectionTable({ corrections, hasSeveral }: CorrectionTableProps) {
  return (
    <TableBox label="Corrections">
      <table className="w-full min-w-[720px] text-left">
        <thead>
          <tr>
            <th scope="col">Field</th>
            <th scope="col">Value before</th>
            <th scope="col">Corrected value</th>
            <th scope="col">Reason</th>
            <th scope="col">By</th>
          </tr>
        </thead>
        <tbody>
          {corrections.map((correction) => {
            const field = correction.field as HeaderField;
            const place = [
              hasSeveral && `invoice ${correction.invoice_position}`,
              correction.line_item && `line item ${correction.line_item}`,
            ].filter(Boolean);
            return (
              <tr key={correction.id}>
                <th scope="row" className="font-normal">
                  {fieldLabel(field)}
                  {place.length > 0 && (
                    <div className="text-[13px] text-muted">{place.join(", ")}</div>
                  )}
                </th>
                <td className="wrap-anywhere">{displayValue(field, correction.previous_value)}</td>
                <td className="font-bold wrap-anywhere">
                  {displayValue(field, correction.corrected_value)}
                </td>
                <td className="wrap-anywhere">
                  {correction.reason ?? <span className="text-muted">No reason given</span>}
                </td>
                <td>
                  {correction.corrected_by ?? "A former user"},{" "}
                  {formatMoment(correction.corrected_at)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </TableBox>
  );
}

const TITLES: Record<string, string> = {
  uploaded: "File uploaded",
  processing_started: "Work started",
  processing_finished: "Text read",
  invoices_extracted: "Invoices found",
  invoices_validated: "Invoices checked",
  invoice_corrected: "Value corrected",
  findings_accepted: "Finding accepted",
  acceptance_withdrawn: "Acceptance taken back",
  review_status_changed: "Status changed",
  reprocess_requested: "Processed again",
  extraction_requested: "Finding invoices again",
  validation_requested: "Checking again",
  retry_scheduled: "Another attempt planned",
  processing_failed: "Processing failed",
  search_indexing_failed: "Preparing for search failed",
  indexed_for_search: "Ready for search by meaning",
};

/** Grouped by day, newest first. */
function Events({ events }: { events: DocumentEvent[] }) {
  const days = Map.groupBy(events.toReversed(), (event) => formatMomentDay(event.created_at));
  return [...days].map(([day, ofDay]) => (
    <section key={day} className="flex flex-col gap-3">
      <SectionTitle>What happened on {day}</SectionTitle>
      <ol className="divide-y divide-line overflow-hidden rounded-[10px] border border-line bg-white">
        {ofDay.map((event) => (
          <li
            key={`${event.created_at} ${event.event_type}`}
            className="grid grid-cols-[52px_minmax(0,1fr)] gap-4 px-5 py-3.5 sm:grid-cols-[76px_minmax(0,1fr)]"
          >
            <time dateTime={event.created_at} className="text-muted">
              {formatTime(event.created_at)}
            </time>
            <div className="wrap-anywhere">
              <div className="font-semibold">
                {TITLES[event.event_type] ?? readable(event.event_type.replaceAll("_", " "))}
              </div>
              <div className="text-muted">
                {readable(event.message)} {event.username ? `By ${event.username}` : "Automatic"}
              </div>
            </div>
          </li>
        ))}
      </ol>
    </section>
  ));
}
