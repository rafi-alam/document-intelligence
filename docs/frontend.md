# Web application

The web application is in `frontend/`. It is a Next.js application that shows what the
[API](api.md) knows. It has no database, no secrets and no rules of its own: the backend checks
every request again, whatever the pages allow.

```mermaid
flowchart LR
    Browser -->|pages, scripts| Web[Next.js server, port 3000]
    Browser -->|data, uploads, original files| API[API, port 8000]
```

The browser calls the API itself, so uploads and long PDFs do not pass through a second server.

## Pages

| Page | Shows |
| --- | --- |
| `/sign-in` | User name and password. Afterwards it goes to the page that was asked for. |
| `/` | Overview: counts by status, what to check first, average processing times |
| `/upload` | Several files at once, each with its own progress and result |
| `/documents` | All documents with filters |
| `/documents/{id}` | Invoice: the original with one list of values, their problems and corrections |
| `/documents/{id}/comparisons` | The same invoice in other documents, field by field |
| `/documents/{id}/history` | Corrections, and everything that happened |
| `/search` | By meaning or by exact words, with filters |

People with the role `viewer` see no buttons that change something.

## Reviewing an invoice

- **Where a value comes from:** select a value, and its place is marked in the document. In PDFs with
  text the mark is on the page itself. For scans and pictures it is in the **Text** view, because the
  position on the picture is not stored. For spreadsheets the cell is marked.
- **Excel and CSV files** are shown at full width, with the titles of the columns at the top. A cross
  or an exclamation mark beside the row number means that its invoice needs a check, and the cells in
  question are colored. Select a row to open its invoice below. If the sheet is wider than the page,
  the sides that hide something get a shadow, and arrows move the columns.
- **One list of values** says for each value whether it is right, and what it should be if that is
  known. For a spreadsheet, the values of the same invoice in another document stand beside it. What
  needs a person comes first. **Correct**, or the pencil, opens the change inside the row, where one
  button fills in the value of the other document or of the sum. Nothing is saved before **Save**.
- **Uncertain or missing values:** **Confirm** keeps an uncertain value, **Enter** adds a missing one,
  and **Accept** says that it is right to be missing. Nothing is ever filled in with a guess.
- **Problems** are named above the list. If the invoice is right all the same, accept them there with
  a reason. See [accepting](api.md#accepting-a-finding). **Undo** takes that back.
- What was read is always kept. A corrected value shows what the document said.

## Folders

```text
frontend/
  src/
    app/          addresses of the pages; each file only names the page to show
    features/     one folder for each part: session, overview, upload, documents,
                  review, comparisons, history, search
    components/   buttons, fields, notices and other parts without knowledge of invoices
    api/          every call to the backend, and its types
    format/       amounts, dates and codes, written for people
  scripts/        copies the files that pdf.js needs before each build
  tests/          same folders as src, plus made-up samples in support/
```

`src/api/schema.ts` is generated from the backend, so a changed answer of the API shows up as a type
error. With the system running, `npm run api-types` writes it again.

## Decisions

| Choice | Reason |
| --- | --- |
| Next.js, React, TypeScript, Tailwind CSS | The assignment's suggested stack. |
| Data loaded in the browser | Every page needs a sign-in and changes while files are processed, so building pages on the server would gain nothing. |
| TanStack Query | Loads, repeats and refreshes data. Without it, each page would need its own code for this. Pages ask every 2 seconds while something is being processed, and rarely otherwise. |
| pdf.js (`pdfjs-dist`) | Draws a PDF page and says where its text is, which the mark needs. Long files load in pieces. |
| Public Sans from `@fontsource-variable` | The font is part of the application, so no request goes to a font service. |
| Filters in the address | The back button works, and a filtered list can be bookmarked. |
| One request for each uploaded file | Each file has its own progress, and a failure does not stop the others. |
| Amounts stay text | JavaScript numbers would round long amounts. |

For development only: ESLint and Prettier (style), Vitest, Testing Library and jsdom (tests), and
openapi-typescript (types from the backend).

## Security

- The sign-in is a cookie that scripts cannot read. Nothing about it is stored by the pages.
- Text from documents is always shown as text, never as HTML.
- A Content Security Policy lets the browser load scripts and data only from the application and the
  API.
- After signing in, only addresses inside the application are opened.

## Developing

The tests need only Docker:

```powershell
docker compose run --rm --build web-checks
```

This checks the style and the types, and runs the tests. To see changes while you edit, install
[Node.js 24](https://nodejs.org), start the system, and stop only its web container, because both
use port 3000:

```powershell
docker compose stop web
cd frontend
npm ci
npm run dev
```

`npm run check` does the same as the container above. `npm run format` corrects the style.

## Known limits

- Line items can be corrected, but not added or removed.
- A correction cannot be undone with one button. Correct the value back instead; both steps stay in
  the history.
- TIFF and Excel files are shown as text and tables, because browsers cannot show the originals.
- The language is English.
- Open it as `http://localhost:3000`. With `http://127.0.0.1:3000` the API refuses the sign-in, because
  that address is not in `CORS_ORIGINS`.
