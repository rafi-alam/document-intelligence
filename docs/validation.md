# How invoices are checked and compared

After the invoices of a document are found, a third background job checks them. It uses fixed rules
and no language model, so it costs nothing and gives the same answer every time.

```mermaid
flowchart LR
    Invoices[Stored invoices] --> Single[Check each invoice by itself]
    Single --> Search[Find the same invoice in other documents]
    Search --> Compare[Compare field by field]
    Single --> Findings[(Findings)]
    Compare --> Findings
    Compare --> Reports[(Comparison reports)]
    Findings --> Status[Status of invoice and document]
```

The checks never change an extracted value. They say what does not fit, not which value is right. When
a person [corrects a value](api.md#correcting), the checks run again and use the corrected one.

## Status

| Status | Meaning |
| --- | --- |
| `valid` | Nothing needs a check. |
| `needs_review` | Nothing is proven wrong, but a person has to look. |
| `invalid` | At least one error. A person has to look. |

A document is `needs_review` when any of its invoices is not `valid`, when its text was hard to read,
or when no invoice was found.

A person can [accept a finding](api.md#accepting-a-finding) as it is. It stays in the results, but no
longer counts for the status.

## Checks on one invoice

| Rule | Severity | Meaning |
| --- | --- | --- |
| `missing_field` | error | A mandatory field is not in the document. |
| `unconfirmed_field` | warning | A value is unreadable or uncertain. See the reasons in [extraction](extraction.md). |
| `line_total_mismatch` | error | Quantity times unit price is not the line total. `info` if rounding of the printed price explains it. |
| `subtotal_mismatch` | error | The line items do not add up to the subtotal, or to the total if there is no subtotal. |
| `tax_mismatch` | error or warning | The tax differs from the tax of the line items (error), or from the rate printed beside it (warning, because part of an invoice can be free of tax). |
| `tax_rate_unusual` | warning | The tax is above 50% of the subtotal. |
| `total_mismatch` | error or warning | Subtotal plus tax is not the total. A warning if the tax may be included already or no tax was found. |
| `mixed_signs` | error | Some amounts are negative and others are not. A credit note, with all of them negative, is fine. |
| `zero_total`, `future_date` | warning | The value is possible but unlikely. |
| `currency_mismatch` | error | Amounts are printed in another currency than the invoice, or several currencies are shown. |

Line totals may be with or without tax; both are accepted. `checks` says for each sum whether it
`passed`, `failed` or was `not_checked` because the invoice does not show the amounts for it. A valid
invoice with `not_checked` was not proven right.

## Finding the same invoice

Every invoice is compared with those of all other documents, and with the others in its own document.
File names are never used. The result depends on number, supplier, date and total:

| Evidence | Result |
| --- | --- |
| Same number and same supplier | `matched` |
| Same number, similar supplier name, and same date or total | `matched` |
| Same number, but the supplier is missing or different | `possible` if the rest agrees |
| The number is missing or only looks alike, but supplier, date and total agree | `possible` |
| Different numbers, or the same number from another supplier | not the same invoice |

Capital letters, spaces, punctuation and endings such as "Ltd" do not matter. Numbers that "look
alike" differ by leading zeros (Excel drops them), by a prefix (`20417` and `INV-20417`), or by
characters that OCR confuses (`O` and `0`).

What a match means depends on where the two come from:

| Pair | Result |
| --- | --- |
| Two PDFs or images, or two spreadsheet rows | A copy: `duplicate_invoice` if everything agrees, `duplicate_invoice_number` if something differs. Both are errors, on both invoices. |
| A PDF or image and a spreadsheet row | Expected. Only differences are reported, as `cross_document_mismatch`. |
| `possible` match | `possible_duplicate` or `uncertain_match`, a warning. A person decides. |

A new document can therefore change the status of an older one. The history of the older document
then shows `review_status_changed`.

## Comparison report

```json
{
  "field": "total",
  "document_a_value": "1500.00",
  "document_b_value": "1550.00",
  "status": "mismatch",
  "difference": "50.00",
  "requires_review": true
}
```

`status` is `match`, `similar` (names written differently), `mismatch`, `missing_in_a`,
`missing_in_b` or `missing_in_both`. A value that only one side shows is not a problem: lists often
have fewer columns. Line items are paired by description, then by amounts, and only the differences
are listed. A different description alone is not reported.

## Endpoints

All start with `/api/v1`.

| Endpoint | Use |
| --- | --- |
| `GET /validations` | Results for every invoice. Filters: `document_id`, `status`. |
| `GET /verifications` | Comparison reports. Filters: `document_id`, `other_document_id`, `kind`, `match_status`, `requires_review`, `invoice_id`. |
| `GET /verifications/summary?document_a_id=...&document_b_id=...` | How two documents relate, and which invoices are in only one of them. |
| `POST /documents/{id}/validation` | Checks a document again, for example after a setting changed. |

## Settings

In `.env`, followed by `docker compose up --detach --wait`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `VALIDATION_REQUIRED_FIELDS` | number, date, supplier, currency, total | Fields that every invoice must have. |
| `VALIDATION_AMOUNT_TOLERANCE` | `0.01` | Largest difference that counts as rounding. It is for currencies with two decimals and scaled for others: 1 yen. |
| `VALIDATION_MAX_TAX_RATE` | `0.5` | Share of the subtotal above which tax is questioned. |

## Known limits

- Discounts, shipping and rounding lines are not extracted, so an invoice with one of them is
  reported as `total_mismatch` or `subtotal_mismatch`. A person can accept that. Set the tolerance to `1` if suppliers round
  totals to whole amounts.
- The checks find amounts that do not fit together. They cannot see a wrong amount that still fits.
- For each invoice at most 20 candidates by number and 20 by date and total are compared.
- If the number was misread in another way than described above, the copy is not found.
- A PDF invoice that is in no spreadsheet is not reported as a problem, because the list may not have
  been uploaded. The summary endpoint shows it.
