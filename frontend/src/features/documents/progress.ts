import type { DocumentDetail } from "@/api/types";
import { formatCount } from "@/format/values";

export interface Progress {
  /** A word or two for a tag. */
  step: string;
  text: string;
  /** From 0 to 1. Null when it is not known. */
  share: number | null;
}

/** Where a document that is being processed stands. */
export function describeProgress({ status, latest_job: job }: DocumentDetail): Progress {
  if (!job || status === "queued" || job.status === "queued") {
    const text = job?.error_message
      ? `${job.error_message} It will be tried again soon.`
      : "Waiting for its turn.";
    return { step: "Waiting", text, share: null };
  }
  const { progress_current: current, progress_total: total } = job;
  const share = total ? current / total : null;
  const place = (noun: string) =>
    total ? `${noun} ${formatCount(Math.min(current + 1, total))} of ${formatCount(total)}` : "";
  switch (job.job_type) {
    case "text_extraction":
      return { step: "Reading text", text: place("Page") || "Opening the file", share };
    case "invoice_extraction":
      return { step: "Finding invoices", text: place("Page") || "Looking for invoices", share };
    default:
      return { step: "Checking", text: "Checking the amounts and comparing invoices", share };
  }
}
