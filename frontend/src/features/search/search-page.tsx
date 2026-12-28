"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { useDocuments, useSemanticSearch, useStatistics } from "@/api/queries";
import type { FoundDocument, SimilarDocument } from "@/api/types";
import { Button } from "@/components/button";
import { INPUT_CLASS } from "@/components/fields";
import { Card, PageTitle, RowList, SectionTitle } from "@/components/layout";
import { ErrorNotice, QueryState } from "@/components/notice";
import { Pagination } from "@/components/pagination";
import { SegmentedControl } from "@/components/segmented-control";
import { DocumentTag } from "@/components/tag";
import { INVOICE_FILTERS, InvoiceFilterFields } from "@/features/documents/filter-fields";
import { useFilters } from "@/features/documents/use-filters";
import { formatCount, plural } from "@/format/values";

import { Highlight } from "./highlight";

const PAGE_SIZE = 10;
const FILTERS = ["q", "mode", ...INVOICE_FILTERS] as const;

const HINTS = {
  meaning: "Finds documents about something, whatever words they use. English works best.",
  words: "Finds documents with all these words. The first letters of a word are enough.",
};
type Mode = keyof typeof HINTS;

export function SearchPage() {
  const { values, page, change } = useFilters(FILTERS);
  const mode: Mode = values.mode === "words" ? "words" : "meaning";
  const { q = "" } = values;
  const filters = Object.fromEntries(INVOICE_FILTERS.map((name) => [name, values[name]]));
  const query = { q, ...filters, page, page_size: PAGE_SIZE };
  const byMeaning = useSemanticSearch(query, mode === "meaning" && q !== "");
  const byWords = useDocuments(query, mode === "words" && q !== "");
  const search = mode === "meaning" ? byMeaning : byWords;

  return (
    <>
      <PageTitle>Search</PageTitle>
      <Card className="flex flex-col gap-3">
        {/* The key fills the box again when the address changes, as with the back button. */}
        <SearchForm key={q} mode={mode} query={q} onSearch={change} />
        <p className="text-muted">{HINTS[mode]}</p>
        <div className="grid grid-cols-2 items-end gap-3 lg:grid-cols-5">
          <InvoiceFilterFields values={filters} onChange={change} />
        </div>
      </Card>
      {q !== "" && (
        <section className="flex flex-col gap-3" aria-busy={search.isFetching}>
          {search.error && search.data && <ErrorNotice error={search.error} />}
          {search.data ? (
            <>
              <SectionTitle>
                {search.data.total === 0
                  ? "Nothing found"
                  : mode === "meaning"
                    ? "Closest first"
                    : plural(search.data.total, "document")}
              </SectionTitle>
              {search.data.items.length > 0 && (
                <RowList>
                  {search.data.items.map((document) => (
                    <Result
                      key={document.id}
                      document={document}
                      words={mode === "words" ? q : ""}
                    />
                  ))}
                </RowList>
              )}
              {mode === "meaning" && <MeaningNote />}
              {search.data.total > PAGE_SIZE && (
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  total={search.data.total}
                  noun="document"
                  onChange={(next) => change({ page: String(next) })}
                />
              )}
            </>
          ) : (
            <QueryState query={search} />
          )}
        </section>
      )}
    </>
  );
}

interface SearchFormProps {
  mode: Mode;
  query: string;
  onSearch: (changes: { q?: string; mode?: string }) => void;
}

function SearchForm({ mode, query, onSearch }: SearchFormProps) {
  const [typed, setTyped] = useState(query);

  function submit(event: FormEvent) {
    event.preventDefault();
    onSearch({ q: typed.trim() });
  }

  return (
    <form role="search" onSubmit={submit} className="flex flex-wrap gap-3">
      <SegmentedControl
        label="Kind of search"
        value={mode}
        options={[
          ["meaning", "By meaning"],
          ["words", "Exact words"],
        ]}
        onChange={(next) => onSearch({ mode: next, q: typed.trim() })}
      />
      <input
        type="search"
        aria-label={mode === "meaning" ? "Search by meaning" : "Search for exact words"}
        placeholder={mode === "meaning" ? "For example: office furniture" : "For example: 20417"}
        value={typed}
        maxLength={200}
        onChange={(event) => setTyped(event.target.value)}
        className={`${INPUT_CLASS} flex-[1_1_300px] text-[17px]`}
      />
      <Button type="submit">Search</Button>
    </form>
  );
}

function MeaningNote() {
  const waiting = useStatistics().data?.documents.pages_to_index ?? 0;
  return (
    <p className="text-muted">
      Every document gets a place in this order, so later results may have little to do with your
      search.
      {waiting > 0 && ` ${plural(waiting, "new page")} cannot be found this way yet.`}
    </p>
  );
}

interface Passage {
  page_number: number;
  sheet_name: string | null;
  text: string | null;
}

/** What both kinds of search found in a document, in one shape. */
function passagesOf(document: FoundDocument | SimilarDocument): Passage[] {
  if ("passages" in document) return document.passages;
  return document.matches.map(({ snippet, ...place }) => ({ ...place, text: snippet }));
}

function Result({ document, words }: { document: FoundDocument | SimilarDocument; words: string }) {
  const passages = passagesOf(document);
  const supplier = document.invoices.only?.supplier_name;
  // The passages by meaning are closest first, and one is enough to recognise the document.
  const shown = words ? passages : passages.slice(0, 1);
  return (
    <li className="flex flex-col gap-1.5 px-5 py-4.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <Link
          href={`/documents/${document.id}`}
          className="text-[17px] font-semibold wrap-anywhere underline underline-offset-2"
        >
          {document.original_filename}
        </Link>
        <DocumentTag document={document} />
      </div>
      {supplier && <div className="text-sm text-muted">{supplier}</div>}
      {shown.map((passage) => (
        <p key={`${passage.page_number} ${passage.text}`} className="max-w-[80ch] wrap-anywhere">
          <span className="text-muted">
            {passage.sheet_name ?? `Page ${formatCount(passage.page_number)}`}:{" "}
          </span>
          <Highlight text={passage.text ?? ""} words={words} />
        </p>
      ))}
    </li>
  );
}
