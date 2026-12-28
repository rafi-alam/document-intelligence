"use client";

import { useEffect, useMemo, type MouseEvent } from "react";

import { useDocumentPage, useSheetPage } from "@/api/queries";
import type { DocumentDetail, SheetPage } from "@/api/types";
import { ArrowButton } from "@/components/button";
import { Icon } from "@/components/icons";
import { BOX, MoreShadows, SectionTitle } from "@/components/layout";
import { QueryState } from "@/components/notice";
import { useOverflow } from "@/components/use-overflow";
import { plural } from "@/format/values";

import { PageChooser } from "./page-chooser";
import { PageWarnings } from "./text-page";

type InvoiceRows = SheetPage["invoices"][number];

interface SheetRow {
  row: number;
  cells: Record<string, unknown>;
}

const NOTHING: SheetPage = { title_row: null, titles: {}, invoices: [] };
/** Room for the numbers of the rows, which stay in view. */
const ROW_NUMBER_WIDTH = 84;

interface SheetViewProps {
  document: DocumentDetail;
  pageNumber: number;
  /** The invoice that is open, counted from 1. */
  position: number;
  /** The cell of the chosen value, such as H2. */
  cell: string | null;
  onPageChange: (pageNumber: number) => void;
  /** Without a cell, the person chose the whole row. */
  onSelect: (position: number, cell: string | null) => void;
}

/** The rows of an Excel or CSV file. Each one leads to its invoice. */
export function SheetView(props: SheetViewProps) {
  const { document, pageNumber, position, cell, onPageChange, onSelect } = props;
  const pages = useDocumentPage(document.id, pageNumber);
  const page = pages.data?.items[0];
  const about = useSheetPage(document.id, pageNumber).data ?? NOTHING;
  const [box, overflow] = useOverflow<HTMLDivElement>();
  const isWide = overflow.left || overflow.right;

  const move = (direction: 1 | -1) =>
    box.current?.scrollBy({ left: direction * box.current.clientWidth * 0.6, behavior: "smooth" });

  const pageCount = document.page_count ?? 0;
  const columnCount = page ? columnsOf(page.table_rows as SheetRow[] | null).length : 0;
  const invoiceCount = about.invoices.length;
  return (
    <section aria-label="The file as uploaded" className="flex min-w-0 flex-col gap-3">
      {page && <PageWarnings page={page} />}
      <div className={`${BOX} overflow-hidden`}>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-4 py-3">
          <div className="min-w-0">
            <SectionTitle>{page?.sheet_name ?? "Rows"}</SectionTitle>
            {page && (
              <p className="text-sm text-muted">
                {invoiceCount ? plural(invoiceCount, "invoice") : "No invoices"},{" "}
                {plural(columnCount, "column")}.{invoiceCount > 1 && " Select a row to check it."}
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
            {pageCount > 1 && (
              <PageChooser pageNumber={pageNumber} pageCount={pageCount} onChange={onPageChange} />
            )}
            {isWide && (
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold">More columns</span>
                <ArrowButton
                  direction="left"
                  aria-label="Columns to the left"
                  disabled={!overflow.left}
                  onClick={() => move(-1)}
                />
                <ArrowButton
                  direction="right"
                  aria-label="Columns to the right"
                  disabled={!overflow.right}
                  onClick={() => move(1)}
                />
              </div>
            )}
          </div>
        </div>
        <div className="relative">
          <div
            ref={box}
            role="region"
            aria-label="Rows and columns"
            tabIndex={0}
            className={`max-h-[min(70vh,520px)] overflow-auto overscroll-x-contain -outline-offset-3 ${pages.isPlaceholderData ? "opacity-50" : ""}`}
          >
            {page ? (
              <Rows
                rows={page.table_rows as SheetRow[] | null}
                about={about}
                position={position}
                cell={cell}
                scrollBox={box}
                onSelect={onSelect}
              />
            ) : (
              <div className="px-4">
                <QueryState query={pages} />
              </div>
            )}
          </div>
          <MoreShadows overflow={overflow} from={ROW_NUMBER_WIDTH} />
        </div>
      </div>
    </section>
  );
}

function columnsOf(rows: SheetRow[] | null): string[] {
  return [...new Set((rows ?? []).flatMap(({ cells }) => Object.keys(cells)))].sort(
    // A to Z, and then AA.
    (a, b) => a.length - b.length || a.localeCompare(b),
  );
}

interface RowsProps {
  rows: SheetRow[] | null;
  about: SheetPage;
  position: number;
  cell: string | null;
  scrollBox: { current: HTMLDivElement | null };
  onSelect: SheetViewProps["onSelect"];
}

function Rows({ rows: all, about, position, cell, scrollBox, onSelect }: RowsProps) {
  const columns = useMemo(() => columnsOf(all), [all]);
  // The titles stand at the top instead.
  const rows = useMemo(
    () => (all ?? []).filter(({ row }) => row !== about.title_row),
    [all, about.title_row],
  );
  const owners = useMemo(
    () => new Map(about.invoices.flatMap((invoice) => invoice.rows.map((row) => [row, invoice]))),
    [about.invoices],
  );
  const numeric = useMemo(
    () => new Set(columns.filter((column) => isNumeric(column, rows, owners))),
    [columns, rows, owners],
  );
  const current = about.invoices.find((invoice) => invoice.position === position);
  const firstRow = current?.rows[0];
  const marked = cell ?? (firstRow ? `row-${firstRow}` : null);

  useEffect(() => {
    const box = scrollBox.current;
    const target = marked && box?.querySelector<HTMLElement>(`[data-cell="${marked}"]`);
    if (box && target) showInside(box, target, cell !== null);
  }, [scrollBox, marked, cell, rows]);

  function choose({ target }: MouseEvent) {
    const row = (target as Element).closest<HTMLElement>("[data-position]");
    if (!row) return;
    const chosen = (target as Element).closest<HTMLElement>("td")?.dataset.cell ?? null;
    onSelect(Number(row.dataset.position), chosen);
  }

  const head = "sticky top-0 z-1 border-b border-line bg-head px-3 py-2 leading-[1.35]";
  return (
    <table className="w-full border-separate border-spacing-0 text-left whitespace-nowrap">
      <thead>
        <tr>
          <th
            scope="col"
            className={`${head} left-0 z-3 font-semibold`}
            style={{ minWidth: ROW_NUMBER_WIDTH }}
          >
            Row
          </th>
          {columns.map((column) => (
            <th
              key={column}
              scope="col"
              className={`${head} font-semibold ${numeric.has(column) ? "text-right" : ""}`}
            >
              <span className="block text-xs text-muted">{column}</span> {about.titles[column]}
            </th>
          ))}
        </tr>
      </thead>
      {/* With the keyboard, the button in front of each row does the same. */}
      <tbody onClick={choose}>
        {rows.map((row) => (
          <Row
            key={row.row}
            row={row}
            columns={columns}
            numeric={numeric}
            owner={owners.get(row.row)}
            isCurrent={owners.get(row.row)?.position === position}
            chosenCell={cell}
          />
        ))}
      </tbody>
    </table>
  );
}

interface RowProps {
  row: SheetRow;
  columns: string[];
  numeric: Set<string>;
  owner: InvoiceRows | undefined;
  isCurrent: boolean;
  chosenCell: string | null;
}

function Row({ row: { row, cells }, columns, numeric, owner, isCurrent, chosenCell }: RowProps) {
  const background = isCurrent ? "bg-chosen" : "bg-white";
  const line = "h-12 border-b border-line px-3 [tr:last-child>&]:border-b-0";
  return (
    <tr
      data-position={owner?.position}
      className={owner ? "group cursor-pointer" : "text-muted"}
      aria-current={isCurrent || undefined}
    >
      <th
        scope="row"
        data-cell={`row-${row}`}
        className={`${line} sticky left-0 z-1 font-semibold ${background} ${
          isCurrent ? "shadow-[inset_4px_0_0_var(--color-brand)]" : ""
        }`}
      >
        {owner ? <RowButton row={row} owner={owner} isCurrent={isCurrent} /> : row}
      </th>
      {columns.map((column) => {
        const name = `${column}${row}`;
        const severity = owner?.open_cells[name];
        const isChosen = isCurrent && name === chosenCell;
        const color = isChosen
          ? "bg-mark font-semibold"
          : severity === "error"
            ? "bg-error-soft font-semibold text-error"
            : severity
              ? "bg-warn-soft font-semibold text-warn"
              : `${background} ${isCurrent ? "font-semibold" : owner ? "group-hover:bg-page" : ""}`;
        return (
          <td
            key={column}
            data-cell={name}
            className={`${line} ${color} ${numeric.has(column) ? "text-right" : ""}`}
          >
            {String(cells[column] ?? "")}
          </td>
        );
      })}
    </tr>
  );
}

const OUTCOMES = {
  valid: ["check", "", "nothing to check"],
  needs_review: ["attention", "text-warn", "needs a check"],
  invalid: ["cross", "text-error", "has errors"],
} as const;

function RowButton({
  row,
  owner,
  isCurrent,
}: Pick<RowProps, "isCurrent"> & { row: number; owner: InvoiceRows }) {
  const outcome = owner.validation_status && OUTCOMES[owner.validation_status];
  return (
    <button
      type="button"
      aria-pressed={isCurrent}
      aria-label={`Row ${row}${outcome ? `, ${outcome[2]}` : ""}`}
      className={`-mx-1.5 flex h-11 items-center gap-2 rounded-md px-1.5 -outline-offset-3 ${outcome?.[1] || "text-muted"}`}
    >
      {row}
      {outcome && <Icon name={outcome[0]} className={outcome[1] ? "" : "text-brand"} />}
    </button>
  );
}

function isNumeric(column: string, rows: SheetRow[], owners: Map<number, InvoiceRows>): boolean {
  const values = rows
    .filter(({ row }) => owners.has(row))
    .map(({ cells }) => cells[column])
    .filter((value) => value !== null && value !== undefined && value !== "");
  return (
    values.length > 0 &&
    values.every((value) => typeof value === "number" || /^-?\d[\d.,\s]*$/.test(String(value)))
  );
}

/** Scrolls only the box, never the page, which would take the list of values out of view. */
function showInside(box: HTMLElement, target: HTMLElement, sideways: boolean) {
  const outer = box.getBoundingClientRect();
  const inner = target.getBoundingClientRect();
  const headHeight = box.querySelector("thead")?.getBoundingClientRect().height ?? 0;
  const above = inner.top - (outer.top + headHeight);
  const below = inner.bottom - outer.bottom;
  if (above < 0) box.scrollTop += above;
  else if (below > 0) box.scrollTop += below;
  if (!sideways) return;
  const before = inner.left - (outer.left + ROW_NUMBER_WIDTH);
  const after = inner.right - outer.right;
  if (before < 0) box.scrollLeft += before;
  else if (after > 0) box.scrollLeft += after + 40;
}
