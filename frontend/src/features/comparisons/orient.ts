import type { Verification } from "@/api/types";

export interface Side {
  isA: boolean;
  here: Verification["document_a"];
  there: Verification["document_a"];
}

/** A comparison is stored once. Here is the invoice in the document that is open. */
export function orient(verification: Verification, documentId: string): Side {
  const { document_a: a, document_b: b } = verification;
  const isA = a.document_id === documentId;
  return isA ? { isA, here: a, there: b } : { isA, here: b, there: a };
}
