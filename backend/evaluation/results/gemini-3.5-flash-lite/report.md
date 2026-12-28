# Evaluation with gemini-3.5-flash-lite

Measured on 2026-12-28, prompt version 1. Linux with 12 processor cores, Python 3.13.18

## Documents

|  | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| Success rate: processed to the end | 100.0% (31 of 31) | 100.0% (11 of 11) | 100.0% (7 of 7) | 100.0% (49 of 49) |
| Failure rate | 0.0% (0 of 31) | 0.0% (0 of 11) | 0.0% (0 of 7) | 0.0% (0 of 49) |
| Of these, sent to a person | 64.5% (20 of 31) | 27.3% (3 of 11) | 57.1% (4 of 7) | 55.1% (27 of 49) |

Broken files refused with the right reason: 100.0% (5 of 5).

## Accuracy of the fields

A field counts as correct when the value is right, or when the document does not show it and the system says so.

| Field | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| invoice number | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| invoice date | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| supplier name | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| customer name | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| currency | 98.0% (48 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 97.6% (82 of 84) |
| subtotal | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| tax | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| total | 100.0% (49 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 98.8% (83 of 84) |
| **All** | 99.7% (391 of 392) | 90.9% (80 of 88) | 100.0% (192 of 192) | 98.7% (663 of 672) |

Line items:

| Field | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| description | 100.0% (622 of 622) | 87.0% (40 of 46) | 100.0% (8 of 8) | 99.1% (670 of 676) |
| quantity | 100.0% (622 of 622) | 89.1% (41 of 46) | 100.0% (8 of 8) | 99.3% (671 of 676) |
| unit price | 100.0% (622 of 622) | 93.5% (43 of 46) | 100.0% (8 of 8) | 99.6% (673 of 676) |
| tax | 100.0% (622 of 622) | 100.0% (46 of 46) | 100.0% (8 of 8) | 100.0% (676 of 676) |
| line total | 100.0% (622 of 622) | 95.7% (44 of 46) | 100.0% (8 of 8) | 99.7% (674 of 676) |
| **All** | 100.0% (3110 of 3110) | 93.0% (214 of 230) | 100.0% (40 of 40) | 99.5% (3364 of 3380) |

Of the 25 fields that are not correct, 19 are empty and 6 hold a wrong value. The system itself marked 10 of the 25 as uncertain.
Line items that are not in the document: 2.

## Accuracy of whole invoices

|  | PDF with text | Scans and photos | Spreadsheets | All |
| --- | --- | --- | --- | --- |
| Found | 100.0% (49 of 49) | 100.0% (11 of 11) | 100.0% (24 of 24) | 100.0% (84 of 84) |
| All 8 header fields correct | 98.0% (48 of 49) | 90.9% (10 of 11) | 100.0% (24 of 24) | 97.6% (82 of 84) |
| Header and every line item correct | 98.0% (48 of 49) | 27.3% (3 of 11) | 100.0% (4 of 4) | 85.9% (55 of 64) |

Invoices reported that are not there: 0.
Invoices with a mistake that the system called valid, so that nobody would look: **5**.

## Validation

Problems that were planted in the documents, and those that the system reported. Doubts about reading (`unconfirmed_field`) are not counted here.

| Problem | Planted | Found | False alarms |
| --- | --- | --- | --- |
| `cross_document_mismatch` | 4 | 4 | 0 |
| `currency_mismatch` | 1 | 1 | 0 |
| `duplicate_invoice` | 4 | 2 | 0 |
| `duplicate_invoice_number` | 2 | 2 | 2 |
| `future_date` | 1 | 1 | 0 |
| `line_total_mismatch` | 1 | 1 | 1 |
| `missing_field` | 6 | 6 | 0 |
| `possible_duplicate` | 2 | 2 | 0 |
| `subtotal_mismatch` | 1 | 1 | 0 |
| `tax_mismatch` | 1 | 1 | 0 |
| `total_mismatch` | 3 | 3 | 1 |
| **All** | 26 | 24 | 4 |

- Planted problems that were found: 92.3% (24 of 26)
- Reported problems that are real: 85.7% (24 of 28)
- Invoices with exactly the right result: 96.4% (81 of 84)

## Comparing documents

- Pairs found, with the right differences: 87.5% (7 of 8)
- Pairs reported that are not in the labels, or with other differences: 1

## Processing time

Seconds for one document (median), one at a time and without waiting in the queue.

|  | Documents | Reading the text | Language model | Everything else | All | Slowest |
| --- | --- | --- | --- | --- | --- | --- |
| PDF with text | 31 | 0.0 | 4.0 | 0.1 | 4.0 | 85.9 |
| Scans and photos | 11 | 0.8 | 4.0 | 0.1 | 4.9 | 39.8 |
| Spreadsheets | 7 | 0.0 | 1.7 | 0.1 | 1.7 | 17.2 |

All documents together have 72 pages.

## Every mistake

| Where | Field | Right | System | Marked uncertain |
| --- | --- | --- | --- | --- |
| consulting.pdf no. 1 | currency | GBP | (empty) | yes |
| glass-blurred.jpg no. 1 | invoice number | TVG-5528 | (empty) | yes |
| glass-blurred.jpg no. 1 | invoice date | 2026-11-27 | (empty) | yes |
| glass-blurred.jpg no. 1 | supplier name | Tamar Valley Glass | Tamar Vatiey Glass | yes |
| glass-blurred.jpg no. 1 | customer name | Moorland Windows | (empty) | yes |
| glass-blurred.jpg no. 1 | currency | GBP | (empty) | yes |
| glass-blurred.jpg no. 1 | subtotal | 938.00 | (empty) | yes |
| glass-blurred.jpg no. 1 | tax | 187.60 | (empty) | yes |
| glass-blurred.jpg no. 1 | total | 1125.60 | (empty) | yes |
| packaging-scan.pdf no. 1, line 2 | unit price | 2.15 | 215 | no |
| notebooks-photo.jpg no. 1, line 1 | quantity | 150 | (empty) | no |
| notebooks-photo.jpg no. 1, line 2 | quantity | 20 | (empty) | no |
| dairy-small.png no. 1, line 1 | description | Whole milk, 2 l | Whole milk, 2 | no |
| seating-fax.tiff no. 1, line 9 | description | Theater seat, row I | Theater seat, row \| | no |
| carpets-sideways.pdf no. 1, line 1 | description | Wool rug 2 x 3 m | Wool rug2x3m | no |
| hardware-faded-receipt.jpg no. 1, line 1 | quantity | 3 | (empty) | no |
| hardware-faded-receipt.jpg no. 1, line 1 | unit price | 6.50 | (empty) | no |
| hardware-faded-receipt.jpg no. 1, line 1 | line total | 19.50 | (empty) | no |
| hardware-faded-receipt.jpg no. 1, line 2 | description | Wood filler | (empty) | no |
| nursery-wrong-total.jpeg no. 1, line 1 | description | Birch tree, 2 m | Birch tree, | no |
| nursery-wrong-total.jpeg no. 1, line 1 | quantity | 8 | (empty) | yes |
| glass-blurred.jpg no. 1, line 1 | description | Double glazed unit | (empty) | no |
| glass-blurred.jpg no. 1, line 1 | quantity | 7 | (empty) | no |
| glass-blurred.jpg no. 1, line 1 | unit price | 134.00 | (empty) | no |
| glass-blurred.jpg no. 1, line 1 | line total | 938.00 | (empty) | no |

| Invoice | Problem not found | False alarm |
| --- | --- | --- |
| catering-discount.pdf no. 1 | - | total_mismatch |
| packaging.pdf no. 1 | duplicate_invoice | duplicate_invoice_number |
| packaging-scan.pdf no. 1 | duplicate_invoice | duplicate_invoice_number, line_total_mismatch |

