# Evaluation with stand-in

> **This is not the accuracy of AI extraction.** A stand-in answered from the labels, as a language
> model without mistakes would. The numbers show how well everything around the model works: OCR,
> reading of numbers and dates, checks and comparisons.

Measured on 2026-12-28, prompt version 1. Linux with 4 processor cores, Python 3.13.18

## Documents

|  | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| Success rate: processed to the end | 100.0% (31 of 31) | 100.0% (11 of 11) | 100.0% (7 of 7) | 100.0% (49 of 49) |
| Failure rate | 0.0% (0 of 31) | 0.0% (0 of 11) | 0.0% (0 of 7) | 0.0% (0 of 49) |
| Of these, sent to a person | 61.3% (19 of 31) | 72.7% (8 of 11) | 57.1% (4 of 7) | 63.3% (31 of 49) |

Broken files refused with the right reason: 100.0% (5 of 5).

## Accuracy of the fields

A field counts as correct when the value is right, or when the document does not show it and the system says so.

| Field | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| invoice number | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| invoice date | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| supplier name | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| customer name | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| currency | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| subtotal | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| tax | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| total | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| **All** | 100.0% (392 of 392) | 90.9% (80 of 88) | 100.0% (192 of 192) | 98.8% (664 of 672) |

Line items:

| Field | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| description | 100.0% (622 of 622) | 89.1% (41 of 46) | 100.0% (8 of 8) | 99.3% (671 of 676) |
| quantity | 100.0% (622 of 622) | 91.3% (42 of 46) | 100.0% (8 of 8) | 99.4% (672 of 676) |
| unit price | 100.0% (622 of 622) | 93.5% (43 of 46) | 100.0% (8 of 8) | 99.6% (673 of 676) |
| tax | 100.0% (622 of 622) | 100.0% (46 of 46) | 100.0% (8 of 8) | 100.0% (676 of 676) |
| line total | 100.0% (622 of 622) | 97.8% (45 of 46) | 100.0% (8 of 8) | 99.9% (675 of 676) |
| **All** | 100.0% (3110 of 3110) | 94.3% (217 of 230) | 100.0% (40 of 40) | 99.6% (3367 of 3380) |

Of the 21 fields that are not correct, 21 are empty and 0 hold a wrong value. The system itself marked 21 of the 21 as uncertain.
Line items that are not in the document: 0.

## Accuracy of whole invoices

|  | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| Found | 100.0% (49 of 49) | 100.0% (11 of 11) | 100.0% (24 of 24) | 100.0% (84 of 84) |
| All 8 header fields correct | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| Header and every line item correct | 100.0% (49 of 49) | 27.3% (3 of 11) | 100.0% (4 of 4) | 87.5% (56 of 64) |

Invoices reported that are not there: 0.
Invoices with a mistake that the system called valid, so that nobody would look: **0**.

## Validation

Problems that were planted in the documents, and those that the system reported. Doubts about reading (`unconfirmed_field`) are not counted here.

| Problem | Planted | Found | False alarms |
| --- | --- | --- | --- |
| `cross_document_mismatch` | 4 | 4 | 0 |
| `currency_mismatch` | 1 | 1 | 0 |
| `duplicate_invoice` | 4 | 4 | 0 |
| `duplicate_invoice_number` | 2 | 2 | 0 |
| `future_date` | 1 | 1 | 0 |
| `line_total_mismatch` | 1 | 1 | 0 |
| `missing_field` | 6 | 6 | 0 |
| `possible_duplicate` | 2 | 2 | 0 |
| `subtotal_mismatch` | 1 | 1 | 0 |
| `tax_mismatch` | 1 | 1 | 0 |
| `total_mismatch` | 3 | 3 | 1 |
| **All** | 26 | 26 | 1 |

- Planted problems that were found: 100.0% (26 of 26)
- Reported problems that are real: 96.3% (26 of 27)
- Invoices with exactly the right result: 98.8% (83 of 84)

## Comparing documents

- Pairs found, with the right differences: 100.0% (8 of 8)
- Pairs reported that are not in the labels, or with other differences: 0

## Processing time

Seconds for one document (median), one at a time and without waiting in the queue.

|  | Documents | Reading the text | Language model | Everything else | All | Slowest |
| --- | --- | --- | --- | --- | --- | --- |
| PDF with text | 31 | 0.0 | 0.0 | 0.1 | 0.1 | 0.6 |
| Scans and photos | 11 | 1.0 | 0.0 | 0.1 | 1.1 | 3.4 |
| Spreadsheets | 7 | 0.0 | 0.0 | 0.1 | 0.1 | 0.1 |

All documents together have 72 pages.

## Every mistake

| Where | Field | Right | System | Marked uncertain |
| --- | --- | --- | --- | --- |
| glass-blurred.jpg no. 1 | invoice number | TVG-5528 | (empty) | yes |
| glass-blurred.jpg no. 1 | invoice date | 2026-11-27 | (empty) | yes |
| glass-blurred.jpg no. 1 | supplier name | Tamar Valley Glass | (empty) | yes |
| glass-blurred.jpg no. 1 | customer name | Moorland Windows | (empty) | yes |
| glass-blurred.jpg no. 1 | currency | GBP | (empty) | yes |
| glass-blurred.jpg no. 1 | subtotal | 938.00 | (empty) | yes |
| glass-blurred.jpg no. 1 | tax | 187.60 | (empty) | yes |
| glass-blurred.jpg no. 1 | total | 1125.60 | (empty) | yes |
| packaging-scan.pdf no. 1, line 2 | unit price | 2.15 | (empty) | yes |
| notebooks-photo.jpg no. 1, line 1 | quantity | 150 | (empty) | yes |
| notebooks-photo.jpg no. 1, line 2 | quantity | 20 | (empty) | yes |
| dairy-small.png no. 1, line 1 | description | Whole milk, 2 l | (empty) | yes |
| seating-fax.tiff no. 1, line 9 | description | Theater seat, row I | (empty) | yes |
| carpets-sideways.pdf no. 1, line 1 | description | Wool rug 2 x 3 m | (empty) | yes |
| hardware-faded-receipt.jpg no. 1, line 1 | quantity | 3 | (empty) | yes |
| hardware-faded-receipt.jpg no. 1, line 1 | unit price | 6.50 | (empty) | yes |
| nursery-wrong-total.jpeg no. 1, line 1 | description | Birch tree, 2 m | (empty) | yes |
| glass-blurred.jpg no. 1, line 1 | description | Double glazed unit | (empty) | yes |
| glass-blurred.jpg no. 1, line 1 | quantity | 7 | (empty) | yes |
| glass-blurred.jpg no. 1, line 1 | unit price | 134.00 | (empty) | yes |
| glass-blurred.jpg no. 1, line 1 | line total | 938.00 | (empty) | yes |

| Invoice | Problem not found | False alarm |
| --- | --- | --- |
| catering-discount.pdf no. 1 | - | total_mismatch |

