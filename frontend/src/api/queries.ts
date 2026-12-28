/** Everything the pages read from the backend and change in it. */
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { request, type QueryValues } from "./client";
import type {
  Correction,
  CorrectionRequest,
  DocumentComparison,
  DocumentDetail,
  DocumentEvent,
  DocumentPage,
  DocumentStatus,
  FoundDocument,
  Invoice,
  Page,
  SheetPage,
  SimilarDocument,
  Statistics,
  User,
  Validation,
  Verification,
} from "./types";

const BUSY_INTERVAL = 2_000;
const QUIET_INTERVAL = 30_000;

export function isBusy(status: DocumentStatus): boolean {
  return status === "queued" || status === "processing";
}

/** First part of every key that belongs to documents. A change makes all of them out of date. */
const DOCUMENTS = "documents";

export function refreshDocuments(client: QueryClient): Promise<void> {
  return client.invalidateQueries({ queryKey: [DOCUMENTS] });
}

// ---- Sign-in

export const SESSION_KEY = ["session"];

export function useSession() {
  return useQuery({
    queryKey: SESSION_KEY,
    queryFn: ({ signal }) => request<User>("/auth/me", { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: true,
  });
}

export function useSignIn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      request<{ user: User }>("/auth/login", {
        method: "POST",
        body: new URLSearchParams({ username, password }),
      }),
    onSuccess: ({ user }) => {
      client.clear();
      client.setQueryData(SESSION_KEY, user);
    },
  });
}

export function signOut(): Promise<void> {
  return request("/auth/logout", { method: "POST" });
}

// ---- Documents

export function useStatistics() {
  return useQuery({
    queryKey: [DOCUMENTS, "statistics"],
    queryFn: ({ signal }) => request<Statistics>("/statistics", { signal }),
    refetchInterval: ({ state }) => {
      const counts = state.data?.documents.by_status;
      return counts && (counts.queued || counts.processing) ? BUSY_INTERVAL : QUIET_INTERVAL;
    },
  });
}

export function useDocuments(query: QueryValues, enabled = true) {
  return useQuery({
    queryKey: [DOCUMENTS, "list", query],
    queryFn: ({ signal }) => request<Page<FoundDocument>>("/documents", { query, signal }),
    enabled,
    // The old rows stay while the next page loads.
    placeholderData: keepPreviousData,
    refetchInterval: ({ state }) =>
      state.data?.items.some((item) => isBusy(item.status)) ? BUSY_INTERVAL : QUIET_INTERVAL,
  });
}

export function useSemanticSearch(query: QueryValues, enabled: boolean) {
  return useQuery({
    queryKey: [DOCUMENTS, "semantic", query],
    queryFn: ({ signal }) => request<Page<SimilarDocument>>("/search/semantic", { query, signal }),
    enabled,
    placeholderData: keepPreviousData,
  });
}

export function useDocument(documentId: string) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "detail"],
    queryFn: ({ signal }) => request<DocumentDetail>(`/documents/${documentId}`, { signal }),
    refetchInterval: ({ state }) =>
      state.data && isBusy(state.data.status) ? BUSY_INTERVAL : false,
  });
}

/** One page of the document, as text. Counted from 1. */
export function useDocumentPage(documentId: string, pageNumber: number, enabled = true) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "page", pageNumber],
    queryFn: ({ signal }) =>
      request<Page<DocumentPage>>(`/documents/${documentId}/pages`, {
        query: { page: pageNumber, page_size: 1 },
        signal,
      }),
    enabled,
    placeholderData: keepPreviousData,
  });
}

/** Which rows of an Excel or CSV file belong to which invoice. */
export function useSheetPage(documentId: string, pageNumber: number) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "sheet", pageNumber],
    queryFn: ({ signal }) =>
      request<SheetPage>(`/documents/${documentId}/pages/${pageNumber}/invoices`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export function useHistory(documentId: string) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "history"],
    queryFn: ({ signal }) =>
      request<DocumentEvent[]>(`/documents/${documentId}/history`, { signal }),
  });
}

export function useCorrections(documentId: string, page: number) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "corrections", page],
    queryFn: ({ signal }) =>
      request<Page<Correction>>(`/documents/${documentId}/corrections`, {
        query: { page },
        signal,
      }),
    placeholderData: keepPreviousData,
  });
}

// ---- Invoices

/** The invoice at one position of a document, counted from 1. */
export function useInvoice(documentId: string, position: number) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "invoice", position],
    queryFn: ({ signal }) =>
      request<Page<Invoice>>(`/documents/${documentId}/invoices`, {
        query: { page: position, page_size: 1 },
        signal,
      }),
    placeholderData: keepPreviousData,
  });
}

/** What the checks said about the invoice at one position. */
export function useValidation(documentId: string, position: number, enabled: boolean) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "validation", position],
    queryFn: ({ signal }) =>
      request<Page<Validation>>("/validations", {
        query: { document_id: documentId, page: position, page_size: 1 },
        signal,
      }),
    enabled,
    placeholderData: keepPreviousData,
  });
}

export function useVerifications(documentId: string) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "verifications"],
    queryFn: ({ signal }) =>
      request<Page<Verification>>("/verifications", {
        query: { document_id: documentId, page_size: 100 },
        signal,
      }),
  });
}

/** The other places where one invoice was found. */
export function useVerificationsOf(documentId: string, invoiceId: string | undefined) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "verifications", invoiceId],
    queryFn: ({ signal }) =>
      request<Page<Verification>>("/verifications", {
        query: { invoice_id: invoiceId, page_size: 100 },
        signal,
      }),
    enabled: invoiceId !== undefined,
  });
}

export function useDocumentComparison(documentId: string, otherId: string) {
  return useQuery({
    queryKey: [DOCUMENTS, documentId, "comparison", otherId],
    queryFn: ({ signal }) =>
      request<DocumentComparison>("/verifications/summary", {
        query: { document_a_id: documentId, document_b_id: otherId },
        signal,
      }),
  });
}

// ---- Changes

/** A change in one document can change others too: a second copy of an invoice, for example. */
function useDocumentChange<Input, Result>(change: (input: Input) => Promise<Result>) {
  const client = useQueryClient();
  return useMutation({ mutationFn: change, onSuccess: () => refreshDocuments(client) });
}

export type Restart = "reprocess" | "extraction";

export function useRestart(documentId: string) {
  return useDocumentChange(({ action, discard = false }: { action: Restart; discard?: boolean }) =>
    request(`/documents/${documentId}/${action}`, {
      method: "POST",
      query: { discard_corrections: discard || undefined },
    }),
  );
}

export function useCorrect(invoiceId: string) {
  return useDocumentChange((body: Partial<CorrectionRequest>) =>
    request(`/invoices/${invoiceId}/corrections`, { method: "POST", body }),
  );
}

export function useAccept(invoiceId: string) {
  return useDocumentChange((body: { finding_ids: string[]; reason: string }) =>
    request(`/invoices/${invoiceId}/acceptances`, { method: "POST", body }),
  );
}

export function useWithdraw(invoiceId: string) {
  return useDocumentChange(async (acceptanceIds: string[]) => {
    for (const id of acceptanceIds) {
      await request(`/invoices/${invoiceId}/acceptances/${id}`, { method: "DELETE" });
    }
  });
}
