# Architecture

One backend codebase (a modular monolith) runs as three processes: the API, the worker and the
scheduler. They share PostgreSQL and a folder of uploaded files. The [web application](frontend.md) is
a separate codebase that only talks to the API.

```mermaid
flowchart LR
    Web[Web server] -->|pages| Browser
    Browser -->|upload, status, search, corrections| API
    API -->|file| Files[(Uploaded files)]
    API -->|document and job| DB[(PostgreSQL)]
    API -->|job id| Queue[(Redis)]
    Queue --> Worker
    Files --> Worker
    Worker -->|pages, invoices, progress| DB
    Worker -->|text of a document| LLM[Language model]
    Scheduler -->|lost jobs, pages to index| Queue
```

## What happens to an upload

1. The API copies the file to disk in pieces while computing its SHA-256 fingerprint. A file with a
   known fingerprint is reported as a duplicate and not processed again.
2. It checks the contents against the extension. A program renamed to `.pdf` is refused.
3. It stores the document and a job in one transaction, then sends the job id to Redis.
4. A worker claims the job, reads the file page by page and saves each page as it goes.
5. A second job finds the invoices in that text. See [extraction](extraction.md). Without a language
   model key this step is left out.
6. A third job checks the invoices and compares them with those of all other documents. See
   [validation](validation.md). It does not use the language model.
7. The document ends as `completed`, `needs_review` or `failed`.
8. Beside all this, a separate job prepares the text for semantic search. See [search](search.md).
9. A person can correct a value. Step 6 then runs again with the corrected value, and the extracted
   one is kept. A person can also accept a finding as it is; then only the status changes. See
   [API](api.md).

## How each format is read

| Format | Method |
| --- | --- |
| PDF | Decided for each page. Text in the file is used directly. Pages that are pictures, have garbled fonts, or have only a small stamp over a scan go to OCR. |
| JPG, PNG, TIFF | OCR. Each TIFF frame is a page. Phone photo rotation is applied. |
| XLSX, XLS | Every sheet, hidden ones included, with cell positions. |
| CSV | Encoding and separator are detected. Values stay exactly as written. |

Text is rebuilt row by row, so "Total" and the amount at the other end of the line stay together.
Spreadsheets are stored in blocks of 500 rows.

### Poor scans

Every page is straightened and, if small, enlarged. When the reading is unsure or incomplete, the
page is turned upright, cleaned of shadows and speckle, and read again. The best reading is kept. A
page whose words stand on their side is always turned, also when the reading looks sure.

Confidence alone is not enough: in testing, a shadow hid a full column of amounts while the labels
still scored 95%. So the reader also counts letter-sized marks outside the words it read, and
flags the page with `text_may_be_missing` when too many remain.

### What is flagged

Nothing is guessed or dropped silently. Warnings on a page or document include
`low_ocr_confidence`, `text_may_be_missing`, `no_text_found`, `page_unreadable`, `file_repaired`,
`formulas_not_calculated`, `cell_errors` and `encoding_guessed`. If one page of a document is
damaged, the others are still read. Damaged and password-protected files fail with a clear reason
and are not retried.

## Background jobs

PostgreSQL is the record of every job; a Redis message only says "look at this job".

- **One worker per job.** Claiming is a single conditional update, so repeated messages do nothing.
- **One active job of each type per document,** enforced by a unique index.
- **Resume.** Pages are saved as they are read. A retry skips pages already saved.
- **Retries.** An unexpected crash is retried, three attempts in all.
- **Lost work.** Each minute the scheduler looks for jobs with no progress for ten minutes, and for
  waiting jobs whose message was lost, and sends them again.
- **Comparing one at a time.** A database lock makes sure that two copies of an invoice that are
  processed at the same moment still find each other.
- **Semantic search.** Every 15 seconds the scheduler looks for pages that are not indexed yet. This
  never changes the status of a document.
- **Large documents.** Pages go through OCR in parallel, with only a few in memory at a time.

Raise `WORKER_CONCURRENCY` or `OCR_THREADS` on a bigger machine, or add workers with
`docker compose up --detach --scale worker=3`.

## Decisions

| Choice | Reason |
| --- | --- |
| Next.js, React, TypeScript, Tailwind CSS | The assignment's suggested stack. See [web application](frontend.md) for the libraries. |
| FastAPI, SQLAlchemy, Alembic, PostgreSQL | The assignment's suggested stack. Alembic keeps database changes in order. |
| Celery and Redis | Mature queue with scheduling and time limits. |
| PyMuPDF | Fast on 1,000-page files, and repairs damaged ones. **Its licence is AGPL**, so a closed commercial product needs a paid licence or another library. |
| Tesseract, called directly | Free and runs offline, so OCR sends nothing out. A wrapper library would add little. |
| OpenCV, NumPy, Pillow | Clean-up of scans; Pillow opens images and TIFF frames. |
| openpyxl, xlrd and `csv`, not pandas | pandas would turn invoice number `00123` into `123` and lose cell positions, which later steps cite as sources. |
| Gemini by default, over the OpenAI-style API | Has a free tier. The same API is offered by many providers and by local models, so changing provider only changes settings. |
| httpx2 instead of a provider's library | One small request does not need a library for each provider. It was already used by the tests. |
| Sessions in the database, not signed tokens (JWT) | Signing out or switching off a user works at once, and there is no signing key to keep secret. |
| scrypt from Python for passwords | A recommended method that needs no extra library. |
| Search with PostgreSQL | Finds words among 100,000 pages in well under a second, so a separate search server is not needed. |
| pgvector | Vectors live next to the documents, so filters and semantic search work in one query, without a separate vector database. |
| A local embedding model | No daily limit, and no text is sent out. See [search](search.md). |

## Security

- Every request needs a sign-in, except the health check and signing in itself. This is checked
  before the request is read, so strangers cannot fill the disk with uploads, and a new endpoint is
  protected without extra work.
- Passwords are stored as scrypt hashes, and session tokens as fingerprints. Guessing is limited to
  10 attempts in 15 minutes for each user name.
- The session cookie cannot be read by page scripts, and changes that other websites try to make with
  it are refused.
- The history records who uploaded, corrected, accepted or processed something again.
- Files are checked by content, limited in size and stored under random names.
- The request size limit applies while data is still arriving.
- Zip bombs, oversized images and very long documents are refused.
- Containers run as a normal user without extra privileges.
- Passwords come from `.env`, which Git ignores.
- **The text of documents is sent to the language model provider,** though not for searching. On
  Gemini's free tier Google may use it to improve its products, so use sample invoices only. Real invoices need a paid tier or a
  local model.
- Ports are open to this computer only. Before the system is put on a network it needs HTTPS in front
  of it, or passwords would travel in the clear.

## Known limits

- Handwriting is not supported; Tesseract reads print.
- OCR is set up for English. See `.env.example` to add languages.
- Merged Excel cells give their value to the top-left cell only.
- Speed depends on the processor. See the measurements below.

## Measurements

Measured on 2026-12-27 in Docker on Linux with 4 processor cores, using generated invoices and
the default settings. Real documents are denser and vary more, so expect different numbers. The
accuracy is in [evaluation](evaluation.md).

| File | Time |
| --- | --- |
| PDF with text, 1,000 pages | 4 seconds |
| Scanned PDF, 1,000 pages at 150 DPI | 5 minutes 54 seconds |
| XLSX, 20,000 rows in 2 sheets | 1.3 seconds |
| JPG with tilt, shadow and noise | 1.5 seconds |
| Keyword search that finds 1 of 5,000 documents with 20 pages each | 0.03 seconds |
| Keyword search for a word that is on all of these 100,000 pages | about 1 second |
| Checking a list of 20,000 invoices, all of them also in an earlier list of 20,000 | about 17 seconds |

The 1,000-page files were processed alongside other small files for the first few seconds. On all
1,000 scanned pages the invoice number and total were read correctly. The worker used about 1 GB
of memory. Killing the worker partway through a 60-page scan was also tried: the job was picked up
again and finished. The last three rows were measured outside Docker, with PostgreSQL 16.
