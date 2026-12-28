"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";

import { apiUrl } from "@/api/client";
import { isBusy, refreshDocuments, useDocument, useHistory } from "@/api/queries";
import { buttonClass } from "@/components/button";
import { PageTitle } from "@/components/layout";
import { QueryState } from "@/components/notice";
import { formatMomentDay } from "@/format/values";

import { RestartButton } from "./restart-button";

const TABS = [
  ["Invoice", ""],
  ["Comparisons", "/comparisons"],
  ["History", "/history"],
] as const;

export function useDocumentId(): string {
  return useParams<{ documentId: string }>().documentId;
}

/** Name, actions and tabs around the three pages of a document. */
export function DocumentFrame({ children }: { children: ReactNode }) {
  const documentId = useDocumentId();
  const document = useDocument(documentId);
  const uploadedBy = useHistory(documentId).data?.find(
    (event) => event.event_type === "uploaded",
  )?.username;
  useRefreshWhenDone(document.data && isBusy(document.data.status));

  if (!document.data) return <QueryState query={document} />;
  const { original_filename: name, status, created_at: uploadedAt } = document.data;
  const canRestart = status === "failed" || status === "needs_review";
  return (
    <>
      <title>{`${name} | Document Intelligence`}</title>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <PageTitle>{name}</PageTitle>
          <p className="mt-1.5 text-muted">
            Uploaded {uploadedBy && `by ${uploadedBy} `}on {formatMomentDay(uploadedAt)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {canRestart && <RestartButton documentId={documentId} />}
          <a
            href={apiUrl(`/documents/${documentId}/file`, { download: true })}
            className={buttonClass("secondary")}
          >
            Download
          </a>
        </div>
      </div>
      <Tabs documentId={documentId} />
      {children}
    </>
  );
}

/** When the backend finishes, everything shown about the invoices is out of date. */
function useRefreshWhenDone(isBusyNow: boolean | undefined) {
  const client = useQueryClient();
  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current && isBusyNow === false) void refreshDocuments(client);
    wasBusy.current = isBusyNow ?? false;
  }, [client, isBusyNow]);
}

function Tabs({ documentId }: { documentId: string }) {
  const path = usePathname();
  const invoice = useSearchParams().get("invoice");
  const base = `/documents/${documentId}`;
  return (
    <nav aria-label="Document" className="flex flex-wrap gap-6 border-b border-[#c3cfe6]">
      {TABS.map(([name, ending]) => {
        const isActive = path === base + ending;
        const query =
          invoice && ending !== "/history" ? `?invoice=${encodeURIComponent(invoice)}` : "";
        return (
          <Link
            key={name}
            href={base + ending + query}
            aria-current={isActive ? "page" : undefined}
            className={`-mb-px inline-flex min-h-11 items-center border-b-3 ${
              isActive
                ? "border-brand font-bold"
                : "border-transparent font-medium text-muted hover:text-ink"
            }`}
          >
            {name}
          </Link>
        );
      })}
    </nav>
  );
}
