import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import type { DocumentDetail } from "@/api/types";
import { SheetView } from "@/features/review/sheet-view";

import { renderApp } from "../support/render";

const PAGE = {
  sheet_name: "December",
  warnings: [],
  table_rows: [
    { row: 1, cells: { A: "Number", B: "Total" } },
    { row: 2, cells: { A: "INV-1", B: 34500 } },
    { row: 3, cells: { A: "INV-2", B: 13800 } },
    { row: 4, cells: { A: "Sum", B: 48300 } },
  ],
};
const ABOUT = {
  title_row: 1,
  titles: { A: "Number", B: "Total" },
  invoices: [
    { position: 1, validation_status: "invalid", rows: [2], open_cells: { B2: "error" } },
    { position: 2, validation_status: "valid", rows: [3], open_cells: {} },
  ],
};

beforeEach(() => {
  vi.stubGlobal("fetch", async (url: string) =>
    Response.json(url.endsWith("/invoices") ? ABOUT : { items: [PAGE], total: 1 }),
  );
});

async function show() {
  const onSelect = vi.fn();
  renderApp(
    <SheetView
      document={{ id: "document-1", page_count: 1 } as DocumentDetail}
      pageNumber={1}
      position={1}
      cell="A2"
      onPageChange={vi.fn()}
      onSelect={onSelect}
    />,
  );
  await screen.findByRole("button", { name: "Row 2, has errors" });
  return onSelect;
}

it("puts the titles of the list at the top, not among its rows", async () => {
  await show();
  expect(screen.getByRole("columnheader", { name: "B Total" })).toBeVisible();
  expect(screen.getAllByRole("row")).toHaveLength(4);
  expect(screen.getByText("2 invoices, 2 columns. Select a row to check it.")).toBeVisible();
});

it("opens the invoice of a row, or one of its values", async () => {
  const onSelect = await show();
  await userEvent.click(screen.getByRole("button", { name: "Row 3, nothing to check" }));
  expect(onSelect).toHaveBeenLastCalledWith(2, null);
  await userEvent.click(screen.getByRole("cell", { name: "34500" }));
  expect(onSelect).toHaveBeenLastCalledWith(1, "B2");
});

it("does nothing in a row that belongs to no invoice", async () => {
  const onSelect = await show();
  const row = screen.getByRole("row", { name: /Sum/ });
  expect(within(row).queryByRole("button")).toBeNull();
  await userEvent.click(screen.getByRole("cell", { name: "48300" }));
  expect(onSelect).not.toHaveBeenCalled();
});
