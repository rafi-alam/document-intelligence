# How invoices are extracted

Reading a document ends with its text. A second background job then finds the invoices in that text.

```mermaid
flowchart LR
    Text[Stored pages] --> Kind{Spreadsheet?}
    Kind -->|no| Parts[Numbered lines, in parts]
    Kind -->|yes| Layout[Model names the columns]
    Parts --> Model[Model copies values and names their lines]
    Layout -->|list of invoices| Rows[Code reads every row]
    Layout -->|looks like a printed invoice| Parts
    Model --> Check[Is it printed there?]
    Check --> Read[Turn text into numbers and dates]
    Rows --> Read
    Read --> DB[(Invoices, line items)]
```

## Nothing is invented

The model is not trusted with values, only with finding them.

1. The model copies text exactly as printed and names the line. It never calculates or reformats.
2. The code searches the document for that text. If it is not there, the value is dropped and the
   field is marked `uncertain` with the reason `not_in_document`.
3. The code, not the model, turns the text into a number, date or currency. Text that can be read
   in two ways gives no value: `03/11/2026` could be 3 November or March 11, and `$` is used by many
   countries.

This proves that a value is printed in the document. It does not prove that the model chose the
right one, for example the total and not the amount already paid. [Checking the sums](validation.md)
and the [evaluation](evaluation.md) cover that.

## What each field holds

```json
"total": {
  "value": "1437.50",
  "state": "found",
  "text": "1,437.50",
  "reason": null,
  "source": {"page_number": 1, "quote": "Total\t1,437.50", "ocr_confidence": null,
             "sheet_name": null, "cell": null},
  "correction": null
}
```

| State | Meaning |
| --- | --- |
| `found` | Printed in the document and read in the only possible way. |
| `missing` | The document does not show it. |
| `unreadable` | It is there but cannot be read, such as a cell with `#REF!`. |
| `uncertain` | A person has to check it. `value` may be null; `reason` says why. |
| `corrected` | A person entered or confirmed it. `correction` holds what was extracted. See [API](api.md#correcting). |

- Amounts are strings, so that no digit is lost.
- `ocr_confidence` is measured by the OCR program. There is no confidence for digital text, and the
  model's opinion of itself is not reported as a number, because it is not a measurement.
- Fields from a page that OCR was unsure about are always `uncertain`.
- `requires_review` and `validation_status` come from the [checks](validation.md) that follow.

| Reason | Meaning |
| --- | --- |
| `not_in_document` | The model's text is not in the document. |
| `model_not_sure`, `no_value_given` | The model had doubts, or gave no text. |
| `page_hard_to_read` | OCR was unsure of the page. |
| `day_and_month_unclear`, `not_a_valid_date`, `not_a_known_date_format` | The date has no single reading. |
| `unclear_number_format`, `not_a_single_number`, `unexpected_text_in_number` | The amount has no single reading. |
| `percentage_not_amount` | A tax rate was given where an amount belongs. |
| `currency_symbol_is_shared`, `several_currencies`, `not_a_known_currency` | The currency is not certain. |
| `different_values_in_parts` | Two parts of a long invoice disagree. |
| `rows_disagree`, `rows_of_invoice_not_together` | Rows of one invoice in a sheet disagree or lie apart. |
| `cell_error`, `value_not_readable`, `text_too_long` | The text cannot be used. |

## Long documents

Text is sent in parts of about 12,000 characters (`LLM_PART_CHARACTERS`), cut between pages. An
invoice that runs over the end of a part is joined again. A part that the model cannot take or
finish is cut in half and sent again.

A spreadsheet that lists invoices needs one request for each sheet: the model sees the first 25
rows and names the columns, and the code reads all rows.

## Limits and failures

- Short rate limits are waited out. Longer ones send the job back to the queue. Failed requests can
  count against the daily limit, so one request is tried three times at most, and a job three times.
- Limits are set for each model. `gemini-3.5-flash-lite` is the default because its free tier was
  reported to allow about 500 requests a day in December 2026, against 20 for `gemini-3.8-flash`.
  Google shows the real numbers for a project in
  [AI Studio](https://aistudio.google.com/rate-limit).
- Every answer is saved. If a run stops, for example at the daily limit, **POST
  /documents/{id}/reprocess** continues it and does not ask for the same answers again.
- An answer in the wrong shape is sent back once for repair.
- Documents are untrusted. The prompt says to ignore instructions inside them, and the check above
  drops any value that the document does not show.

## Changing the model

Set `LLM_MODEL`, and for another provider `LLM_BASE_URL` and `LLM_API_KEY`, in `.env`. Any provider
with an OpenAI-style chat API should work. Then run `docker compose up --detach --wait`. To compare
models on one document, run **POST /documents/{id}/extraction** again. Older runs stay in the
database.

## Known limits

- Dates with month names are read in English only.
- One total tax amount is stored. Several tax lines without a printed sum are flagged.
- A list of line items in a sheet must keep the rows of an invoice together.
- Signatures, stamps and logos that OCR cannot read are not seen by the model, which gets text only.
