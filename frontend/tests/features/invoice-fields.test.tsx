import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Finding, Invoice } from "@/api/types";
import { InvoiceFields } from "@/features/review/invoice-fields";
import { toRows, type Match } from "@/features/review/value-rows";

import { answerWith, renderApp, sentBody } from "../support/render";
import { field, finding, invoice, match, validation } from "../support/samples";

interface Options {
  shown?: Invoice;
  findings?: Finding[];
  other?: Match | null;
  canChange?: boolean;
}

function show({ shown = invoice(), findings = [], other = null, canChange = true }: Options = {}) {
  const matches = other ? [other] : [];
  const rows = toRows({
    invoice: shown,
    validation: validation(findings),
    matches,
    shown: other,
  });
  const onSelect = vi.fn();
  renderApp(
    <InvoiceFields
      invoice={shown}
      rows={rows}
      title="In this document"
      match={other}
      canChange={canChange}
      selection={null}
      onSelect={onSelect}
    />,
  );
  return { user: userEvent.setup(), onSelect };
}

/** The rows below the titles. */
const rows = () => screen.getAllByRole("row").slice(1);

describe("correcting", () => {
  it("happens in the row of the value", async () => {
    const fetch = answerWith(202, {});
    const { user, onSelect } = show({ findings: [finding()] });
    expect(rows()[0]).toHaveTextContent("Total35,400.00Should be 34,500.00");
    await user.click(screen.getByRole("button", { name: "Correct total" }));
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ field: "total" }));
    const box = screen.getByLabelText("Correct total", { selector: "input" });
    await user.clear(box);
    await user.type(box, "34,000.00");
    await user.type(screen.getByLabelText("Reason (optional)"), "typing error");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Save" })).toBeNull());
    expect(fetch.mock.calls[0][0]).toMatch(/\/invoices\/invoice-1\/corrections$/);
    expect(sentBody(fetch)).toEqual({
      fields: { total: "34000.00" },
      line_items: [],
      reason: "typing error",
    });
  });

  it("is over after saving, although the checks take the form away at once", async () => {
    let answer: (response: Response) => void = () => {};
    vi.stubGlobal("fetch", () => new Promise<Response>((resolve) => (answer = resolve)));
    const shown = invoice();
    const list = (canChange: boolean) => (
      <InvoiceFields
        invoice={shown}
        rows={toRows({ invoice: shown, validation: null, matches: [], shown: null })}
        title="In this document"
        match={null}
        canChange={canChange}
        selection={null}
        onSelect={vi.fn()}
      />
    );
    const user = userEvent.setup();
    const { rerender } = renderApp(list(true));
    await user.click(screen.getByRole("button", { name: "Correct total" }));
    await user.type(screen.getByLabelText("Correct total", { selector: "input" }), "1");
    await user.click(screen.getByRole("button", { name: "Save" }));
    rerender(list(false));
    answer(Response.json({}));
    await new Promise((resolve) => setTimeout(resolve));
    rerender(list(true));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Save" })).toBeNull());
  });

  it("fills in the suggested value, but saves nothing by itself", async () => {
    const fetch = answerWith(202, {});
    const { user } = show({ findings: [finding()] });
    await user.click(screen.getByRole("button", { name: "Correct total" }));
    await user.click(screen.getByRole("button", { name: "Use 34,500.00" }));
    expect(screen.getByLabelText("Correct total", { selector: "input" })).toHaveValue("34500.00");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("does not send a value that is no number", async () => {
    const fetch = answerWith(202, {});
    const { user } = show();
    await user.click(screen.getByRole("button", { name: "Correct total" }));
    await user.type(screen.getByLabelText("Correct total", { selector: "input" }), "x");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Total: enter a number");
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("a poor scan", () => {
  const poorScan = {
    shown: invoice({
      supplier_name: field("Rahman Stationers", { state: "uncertain" as const }),
      currency: field(null),
      subtotal: field(null),
    }),
    findings: [finding({ rule: "missing_field", field: "currency", expected_value: null })],
  };

  it("puts the open questions first and never fills in a missing value", () => {
    show(poorScan);
    const [supplier, currency, ...others] = rows();
    expect(supplier).toHaveTextContent("Rahman StationersUncertain");
    expect(currency).toHaveTextContent("CurrencyNo valueMissing");
    expect(currency).toHaveTextContent("Nothing was guessed.");
    expect(within(currency).getByRole("button", { name: "Enter currency" })).toBeVisible();
    // A subtotal is not on every invoice, so nobody is asked for it.
    const subtotal = others.find((row) => row.textContent?.startsWith("Subtotal"));
    expect(subtotal).toHaveTextContent("Not every invoice shows this");
  });

  it("confirms a value by sending it unchanged", async () => {
    const fetch = answerWith(202, {});
    const { user } = show(poorScan);
    await user.click(screen.getByRole("button", { name: "Confirm supplier" }));
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(sentBody(fetch)).toEqual({ fields: { supplier_name: "Rahman Stationers" } });
  });

  it("has no buttons for changes if the person may only look", () => {
    show({ ...poorScan, canChange: false });
    expect(screen.queryByRole("button", { name: /^(Confirm|Correct|Enter|Accept)/ })).toBeNull();
  });
});

it("shows what the other document says in a column of its own", () => {
  show({
    findings: [finding({ rule: "cross_document_mismatch", verification_id: "v" })],
    other: match(),
  });
  expect(screen.getByRole("columnheader", { name: "copy.pdf" })).toBeInTheDocument();
  expect(rows()[0]).toHaveTextContent("34,500.00Differs by 900.00");
  const supplier = rows().find((row) => row.textContent?.startsWith("Supplier"));
  expect(supplier).toHaveTextContent("Meghna LimitedSame, written differently");
});
