"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { isBusy, useDocument } from "@/api/queries";
import type { ListedDocument } from "@/api/types";
import { Button } from "@/components/button";
import { ProgressBar } from "@/components/layout";
import { Tag, type Tone } from "@/components/tag";
import { describeProgress } from "@/features/documents/progress";
import { formatSize, plural } from "@/format/values";
import { fileKind, readable } from "@/format/words";

import { useUploads, type UploadItem } from "./upload-context";

export function UploadRow({ item }: { item: UploadItem }) {
  const { retry } = useUploads();
  const { file, state } = item;
  switch (state.step) {
    case "waiting":
      return <Row file={file} tone="busy" status="Waiting" />;
    case "sending": {
      const percent = Math.round(state.share * 100);
      return (
        <Row file={file} tone="busy" status="Uploading">
          <WithBar text={`${percent}% sent`} share={state.share} />
        </Row>
      );
    }
    case "failed":
      return (
        <Row file={file} tone="error" status="Not sent">
          {state.error.message}{" "}
          <Button look="text" onClick={() => retry(item)}>
            Try again
          </Button>
        </Row>
      );
    case "answered": {
      const { status, document, error } = state.result;
      if (!document) {
        return (
          <Row file={file} tone="error" status="Not accepted">
            {error?.message}
          </Row>
        );
      }
      if (status === "duplicate") {
        return (
          <Row file={file} tone="warn" status="Already here">
            The same file was uploaded before, so it was not processed again.{" "}
            <Open id={document.id}>Open the first one</Open>
          </Row>
        );
      }
      return <StoredRow file={file} documentId={document.id} />;
    }
  }
}

/** From here on the backend does the work, and this row follows it. */
function StoredRow({ file, documentId }: { file: File; documentId: string }) {
  const { data: document, error } = useDocument(documentId);
  if (!document) {
    return (
      <Row file={file} tone="busy" status="Sent">
        {error?.message}
      </Row>
    );
  }
  const kind = fileKind(document);
  if (isBusy(document.status)) {
    const { step, text, share } = describeProgress(document);
    return (
      <Row file={file} kind={kind} tone="busy" status={step}>
        {share === null ? text : <WithBar text={text} share={share} />}
      </Row>
    );
  }
  const [tone, status, action] = OUTCOMES[document.status as keyof typeof OUTCOMES];
  return (
    <Row file={file} kind={kind} tone={tone} status={status}>
      {describeOutcome(document)} <Open id={documentId}>{action}</Open>
    </Row>
  );
}

const OUTCOMES = {
  completed: ["good", "Processed", "Open"],
  needs_review: ["warn", "Needs review", "Review"],
  failed: ["error", "Failed", "Open"],
} as const;

export function describeOutcome({ status, invoices, error_message }: ListedDocument): string {
  if (status === "failed") return error_message ?? "The file could not be processed.";
  if (invoices.problem) return readable(invoices.problem);
  const found = `${plural(invoices.count, "invoice")} found`;
  if (status === "needs_review") {
    return invoices.count
      ? `${found}, but parts of the text could not be read with certainty.`
      : "No invoice was found in this document.";
  }
  return invoices.count ? `${found}, nothing to correct.` : "The text was read.";
}

function Open({ id, children }: { id: string; children: string }) {
  return (
    <Link
      href={`/documents/${id}`}
      className="font-semibold text-brand underline underline-offset-2"
    >
      {children}
    </Link>
  );
}

function WithBar({ text, share }: { text: string; share: number }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span>{text}</span>
      <ProgressBar share={share} label={text} />
    </div>
  );
}

interface RowProps {
  file: File;
  kind?: string;
  tone: Tone;
  status: string;
  children?: ReactNode;
}

function Row({ file, kind, tone, status, children }: RowProps) {
  const size = formatSize(file.size);
  return (
    <li className="flex flex-wrap items-center gap-x-5 gap-y-2 px-5 py-3.5">
      <div className="min-w-0 flex-[1_1_220px]">
        <div className="font-semibold wrap-anywhere">{file.name}</div>
        <div className="text-[13px] text-muted">{kind ? `${kind}, ${size}` : size}</div>
      </div>
      <div className="flex-[2_1_300px]">{children}</div>
      <div className="flex-[0_0_150px]">
        <Tag tone={tone}>{status}</Tag>
      </div>
    </li>
  );
}
