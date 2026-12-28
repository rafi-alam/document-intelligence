"use client";

import { useState } from "react";

import { apiUrl } from "@/api/client";
import { useDocumentPage } from "@/api/queries";
import type { DocumentDetail } from "@/api/types";
import { QueryState } from "@/components/notice";
import { SegmentedControl } from "@/components/segmented-control";
import { formatCount } from "@/format/values";
import { fieldLabel } from "@/format/words";

import { PageChooser } from "./page-chooser";
import { PdfPage } from "./pdf-page";
import { toMark, type Selection } from "./selection";
import { TextPage } from "./text-page";

type View = "original" | "text";

interface DocumentViewerProps {
  document: DocumentDetail;
  pageNumber: number;
  selection: Selection | null;
  /** Whether there are values beside the document that can be chosen. */
  hasValues: boolean;
  onPageChange: (pageNumber: number) => void;
}

export function DocumentViewer(props: DocumentViewerProps) {
  const { document, pageNumber, selection, onPageChange } = props;
  const isPdf = document.mime_type === "application/pdf";
  // Browsers cannot show TIFF pictures and Excel files.
  const hasOriginal = isPdf || ["image/jpeg", "image/png"].includes(document.mime_type);
  const [view, setView] = useState<View>("original");
  const shown = hasOriginal ? view : "text";
  const pageCount = document.page_count ?? 0;
  const fileUrl = apiUrl(`/documents/${document.id}/file`);
  const isOnThisPage = selection?.source?.page_number === pageNumber;
  const mark = selection && isOnThisPage ? toMark(selection) : null;

  return (
    <section aria-label="Document" className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageChooser pageNumber={pageNumber} pageCount={pageCount} onChange={onPageChange} />
        {hasOriginal && (
          <SegmentedControl
            label="View"
            look="soft"
            value={view}
            options={[
              ["original", "Original"],
              ["text", "Text"],
            ]}
            onChange={setView}
          />
        )}
      </div>
      {props.hasValues && <SourceNote selection={selection} />}
      {shown === "text" && (
        <PageText documentId={document.id} pageNumber={pageNumber} mark={mark} />
      )}
      {shown === "original" && isPdf && (
        <PdfPage
          url={fileUrl}
          pageNumber={pageNumber}
          mark={mark}
          notFoundHint="This page is a picture, so the value cannot be marked on it. The Text view shows the mark."
        />
      )}
      {shown === "original" && !isPdf && (
        // The file comes from the backend with a sign-in, so Next.js cannot make smaller copies.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={fileUrl}
          alt={`Original of ${document.original_filename}`}
          className="w-full border border-[#c3ccdd] bg-white shadow-float"
        />
      )}
    </section>
  );
}

function PageText({
  documentId,
  pageNumber,
  mark,
}: {
  documentId: string;
  pageNumber: number;
  mark: ReturnType<typeof toMark>;
}) {
  const query = useDocumentPage(documentId, pageNumber);
  const page = query.data?.items[0];
  if (!query.data) return <QueryState query={query} />;
  if (!page) return <p className="text-muted">There is no text on this page.</p>;
  return (
    <div className={query.isPlaceholderData ? "opacity-50" : "contents"}>
      <TextPage page={page} mark={query.isPlaceholderData ? null : mark} />
    </div>
  );
}

function SourceNote({ selection }: { selection: Selection | null }) {
  if (!selection) return <p className="text-muted">Select a value to find it in the document.</p>;
  const { source, field, lineItem } = selection;
  const name = fieldLabel(field) + (lineItem ? ` of line item ${lineItem}` : "");
  if (!source) return <p className="text-muted">{name}: not found in the document.</p>;
  return (
    <p className="wrap-anywhere text-muted">
      {name}, page {formatCount(source.page_number)}:{" "}
      <span className="text-ink">“{source.quote}”</span>
    </p>
  );
}
