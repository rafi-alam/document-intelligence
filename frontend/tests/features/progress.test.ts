import { expect, it } from "vitest";

import type { DocumentDetail } from "@/api/types";
import { describeProgress } from "@/features/documents/progress";

function document(status: string, job: object | null): DocumentDetail {
  return { status, latest_job: job } as DocumentDetail;
}

it("says which page is being read", () => {
  const job = {
    job_type: "text_extraction",
    status: "running",
    progress_current: 41,
    progress_total: 1000,
  };
  expect(describeProgress(document("processing", job))).toEqual({
    step: "Reading text",
    text: "Page 42 of 1,000",
    share: 0.041,
  });
});

it("says why a document waits for another try", () => {
  const job = { job_type: "invoice_extraction", status: "queued", error_message: "Too busy." };
  expect(describeProgress(document("processing", job)).text).toBe(
    "Too busy. It will be tried again soon.",
  );
  expect(describeProgress(document("queued", null)).text).toBe("Waiting for its turn.");
});
