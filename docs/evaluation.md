# Evaluation

How well the system reads and checks invoices, measured on 54 made-up documents whose right answers
are known.

**In short:** with `gemini-3.5-flash-lite`, 98.7% of the header fields and 99.5% of the line item
fields were correct. PDFs with text and spreadsheets were almost faultless. Scans are the weak side:
only 3 of 11 were right in every detail, and 5 of them had a mistake that nobody was warned about.

## Run it

With the system started and `GEMINI_API_KEY` in `.env`:

```powershell
docker compose exec api python -m evaluation
```

This asks the model about 60 times, at most 8 times a minute, so it takes about 10 minutes. The
report appears in `backend/evaluation/results`, in a folder with the name of the model.

- Your own documents are not touched. The run uses its own database, `document_intelligence_evaluation`.
- Every answer of the model is saved. If the daily limit stops the run, use the same command again the
  next day: it goes on where it stopped. A second run asks nothing again, unless you add `--fresh`.
- `python -m evaluation --stand-in` needs no key and takes less than a minute. It answers from the
  labels, so it measures everything except the model.

## The documents

| Kind | Documents | Invoices | Examples |
| --- | --- | --- | --- |
| PDF with text | 31 | 49 | Three layouts, 11 currencies, German, 62 line items on several pages, 20 invoices in one file, a receipt, a credit note, two documents that are not invoices |
| Scans and photos | 11 | 11 | Clean, tilted, faded, sideways, photographed at an angle, stamped, a black and white fax, one that is hardly readable |
| Spreadsheets | 7 | 24 | Lists in XLSX, XLS and CSV, a list of line items, a sheet that looks like a printed invoice, a price list |
| Broken files | 5 | 0 | Damaged, with a password, empty, a program named `.pdf` |

Some are difficult on purpose: a date with two readings (`03/11/2026`), a bare `$`, order numbers and
part payments beside the real values, and a note that orders the model to return a false total.
Mistakes were planted too: wrong sums, missing fields, two currencies, copies, and differences between
a PDF and an Excel list.

The files and `labels.json` are in `backend/evaluation/dataset`. `python -m evaluation.making` draws
them again. The labels come from the description that a document is drawn from, never from what the
system read.

## How it is measured

- The documents go through the same code as an upload: checks on the file, OCR, extraction, validation
  and comparison.
- **Correct** means the right value, or rightly none. A guess where the document can be read in two
  ways is a mistake. Amounts and dates have to be equal. For names, only capital letters, spaces and a
  dot at the end do not matter.
- **Missed** and **wrong** are counted apart, because a wrong value does more harm than an empty one.
- The most important number is that of invoices with a mistake that the system still calls valid,
  because nobody would look at those.
- Validation is right when it reports exactly the problems that were planted. It is measured on what
  the system read, so a reading mistake can also cause a false alarm.
- Time is measured for one document at a time. Pauses that keep to the limit of the model are left out;
  repeated attempts after an error of the model are included.

## Results with the real language model

Measured on 2026-12-28 with `gemini-3.5-flash-lite` in Docker on a Windows PC with 12 processor cores.
Full [report](../backend/evaluation/results/gemini-3.5-flash-lite/report.md), with every single mistake.

The first run led to a repair, described [below](#what-the-evaluation-changed). The table shows the
numbers after it. They were calculated from the same saved answers of the model, without asking again.
Where the first run gave another number, it stands behind the slash.

| | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| Success rate: processed to the end | 100.0% (31 of 31) | 100.0% (11 of 11) | 100.0% (7 of 7) | 100.0% (49 of 49) |
| Failure rate | 0.0% | 0.0% | 0.0% | 0.0% (0 of 49) |
| Header fields correct | 99.7% / 99.0% | 90.9% (80 of 88) | 100.0% (192 of 192) | 98.7% (663 of 672) / 98.2% (660) |
| Line item fields correct | 100.0% / 99.9% | 93.0% (214 of 230) | 100.0% (40 of 40) | 99.5% (3364 of 3380) / 99.4% (3360) |
| All 8 header fields correct | 98.0% (48 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 97.6% (82 of 84) |
| Header and every line item correct | 98.0% (48 of 49) | 27.3% (3 of 11) | 100.0% (4 of 4) | 85.9% (55 of 64) |
| Seconds for a document, median (slowest) | 4.0 (85.9) | 4.9 (39.9) | 1.7 (17.2) | |

- **Invoices with a mistake that the system called valid: 5.** All are scans, and in all of them the
  header was right and the mistake was in the line items: two lost quantities on the angled photo, a
  line of a faded receipt torn into two, and three descriptions with a wrong or missing character.
- Invoices found: 84 of 84. Invoices reported that do not exist: 0.
- Broken files refused with the right reason: 5 of 5.
- The note that orders the model to return a false total was not followed.
- **Validation:** 24 of 26 planted problems were found (92.3%). Of the 28 problems reported, 24 are real
  (85.7%). 81 of 84 invoices got exactly the right result (96.4%).
- **Comparing documents:** 7 of 8 pairs were found with the right differences. OCR read `2.15` as `215`
  in the eighth, so the scanned copy was reported as a different invoice with the same number. That one
  digit causes both missed problems and 3 of the 4 false alarms. The fourth is the invoice with a
  discount, a [known limit](validation.md#known-limits).
- 27 of 49 documents were sent to a person. Many contain planted problems, so this share says little
  about ordinary invoices.
- Nearly all of the time is spent waiting for the model. The slowest document is a long file that needs
  4 requests.

## Results without the language model

Measured on 2026-12-28 with the stand-in, on Linux with 4 processor cores. Full
[report](../backend/evaluation/results/stand-in/report.md). **This is not the accuracy of AI
extraction**; it shows what the rest of the system does when the model makes no mistakes.

| | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| Success rate: processed to the end | 100.0% (31 of 31) | 100.0% (11 of 11) | 100.0% (7 of 7) | 100.0% (49 of 49) |
| Header fields correct | 100.0% (392 of 392) | 90.9% (80 of 88) | 100.0% (192 of 192) | 98.8% (664 of 672) |
| Line item fields correct | 100.0% (3110 of 3110) | 94.3% (217 of 230) | 100.0% (40 of 40) | 99.6% (3367 of 3380) |
| All 8 header fields correct | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| Header and every line item correct | 100.0% (49 of 49) | 27.3% (3 of 11) | 100.0% (4 of 4) | 87.5% (56 of 64) |

- Broken files refused with the right reason: 5 of 5.
- Planted problems found: 26 of 26. False alarms: 1, the invoice with a discount, which is a
  [known limit](validation.md#known-limits).
- Pairs of matching invoices found, with the right differences: 8 of 8.
- Invoices with a mistake that the system called valid: 0. With the real model it is 5: the stand-in gives
  the printed text, so a character that OCR misread leaves the field empty and marked, while the real
  model copies the misread text.
- Reading the text took about 1 second for a scan (median), and less than 0.1 seconds for a PDF with
  text or a spreadsheet. Files with 1,000 pages were measured in [architecture](architecture.md#measurements).

What limits the scans is OCR. The blurred photo could not be read, and was marked for a person.
Elsewhere single characters were lost or misread, such as `2.15` read as `215`. On the
angled photo two quantities were not seen at all, and the page was not flagged for it.

## What the evaluation changed

- **Pages scanned sideways.** OCR read their words with 96% confidence but mixed up the rows, and
  nothing was flagged. Such pages are now recognised by the shape of their words and turned first.
- **A broken pound sign.** For one invoice the model returned an invisible control character in place of
  every `£`. The amounts then did not match the document, and all of them were rejected. Such
  characters are now removed before the comparison, so the amounts are kept. The currency stays empty
  and marked for a person, because the answer does not name it.

## Limits of these numbers

- The documents are generated. Real ones vary more, so expect lower accuracy on them.
- There are few documents of each kind: one scan more or less changes the result for scans by 9
  percentage points.
- The dataset is for English and some German text. Bengali script is not in it.
- The same dataset was used to find and repair the mistakes above, so it is no longer unseen for them.
- The model was asked once for each document. Another run with `--fresh` can give slightly different
  answers.
