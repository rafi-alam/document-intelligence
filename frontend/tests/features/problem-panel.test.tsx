import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { AcceptedList } from "@/features/review/accepted-list";
import { ProblemPanel } from "@/features/review/problem-panel";

import { answerWith, renderApp, sentBody } from "../support/render";
import { finding, invoice, match } from "../support/samples";

const DIFFERENCES = [
  finding({ id: "a", rule: "cross_document_mismatch", verification_id: "v", field: "tax" }),
  finding({ id: "b", rule: "cross_document_mismatch", verification_id: "v", field: "total" }),
];

function show(findings = [finding()], canChange = true) {
  renderApp(
    <ProblemPanel
      invoice={invoice()}
      findings={findings}
      matches={[match()]}
      canChange={canChange}
    />,
  );
  return userEvent.setup();
}

describe("ProblemPanel", () => {
  it("accepts all findings of a comparison, but only with a reason", async () => {
    const fetch = answerWith(200, {});
    const user = show(DIFFERENCES);
    expect(screen.getByRole("heading")).toHaveTextContent("2 values differ from copy.pdf");
    expect(screen.getByRole("link", { name: "Compare side by side" })).toHaveAttribute(
      "href",
      "/documents/document-1/comparisons?invoice=1&comparison=v",
    );
    await user.click(screen.getByRole("button", { name: "Accept as it is" }));
    expect(screen.getByRole("button", { name: "Accept" })).toBeDisabled();
    await user.type(screen.getByLabelText("Why is this right?"), "the list is old");
    await user.click(screen.getByRole("button", { name: "Accept" }));
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(sentBody(fetch)).toEqual({ finding_ids: ["a", "b"], reason: "the list is old" });
  });

  it("shows why the backend refused", async () => {
    answerWith(409, { error: { code: "conflict", message: "The checks still run." } });
    const user = show();
    await user.click(screen.getByRole("button", { name: "Accept as it is" }));
    await user.type(screen.getByLabelText("Why is this right?"), "ok");
    await user.click(screen.getByRole("button", { name: "Accept" }));
    expect(await screen.findByText("The checks still run.")).toBeVisible();
    expect(screen.getByLabelText("Why is this right?")).toHaveValue("ok");
  });

  it("explains only what no row of the list says", () => {
    show([finding({ line_item: 2, field: "line_total", rule: "line_total_mismatch" })]);
    expect(screen.getByText(/^Subtotal 30,000.00 plus tax/)).toBeVisible();
  });

  it("offers no change to a person who may only look", () => {
    show([finding()], false);
    expect(screen.getByText("The total does not add up")).toBeVisible();
    expect(screen.queryByText(/plus tax/)).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

it("takes back every acceptance of a comparison", async () => {
  const fetch = answerWith(200, null);
  const accepted = DIFFERENCES.map((one) => ({
    ...one,
    acceptance: {
      id: `accepted-${one.id}`,
      reason: "the list is old",
      accepted_by: "rafi",
      accepted_at: "2026-12-28T10:00:00Z",
    },
  }));
  renderApp(
    <AcceptedList
      invoiceId="invoice-1"
      findings={accepted}
      matches={[match()]}
      canChange
      hasOpen={false}
    />,
  );
  expect(screen.getByText("Accepted as it is. Nothing left to check.")).toBeVisible();
  expect(screen.getByText(/the list is old/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  expect(fetch.mock.calls.map(([url]) => url.split("/").at(-1))).toEqual([
    "accepted-a",
    "accepted-b",
  ]);
});
