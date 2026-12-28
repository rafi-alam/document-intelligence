# API

All addresses start with `http://localhost:8000/api/v1`. The page <http://localhost:8000/docs> lists
every endpoint with its parameters and lets you try them. It exists in development only.

## Signing in

Every endpoint needs a sign-in, except `/health` and `/auth/login`. Users are managed on the command
line, so that only somebody who controls the server decides who gets in:

```powershell
docker compose exec api python -m app.cli create-user rafi
docker compose exec api python -m app.cli create-user guest --role viewer
docker compose exec api python -m app.cli set-password rafi
docker compose exec api python -m app.cli disable-user guest
docker compose exec api python -m app.cli enable-user guest
```

| Role | May do |
| --- | --- |
| `editor` (default) | Everything |
| `viewer` | Look and search, but not upload, correct, accept or process again |

All users see all documents.

- **On /docs:** choose **Authorize**, enter the user name and password, and leave the other boxes
  empty. After that, direct links such as <http://localhost:8000/api/v1/documents> also work in the
  same browser.
- **Web application:** send the form to `POST /auth/login`. The answer sets a cookie that page scripts
  cannot read. Requests from another address, such as `localhost:3000`, need `credentials:
  "include"`, and the address has to be in `CORS_ORIGINS`.
- **Programs:** send `Authorization: Bearer <access_token>` with the token from the login answer.

A sign-in lasts 12 hours (`SESSION_HOURS`). After 10 failed attempts in 15 minutes, a user name is
blocked until the oldest of them is 15 minutes old.

## Endpoints

| Endpoint | Use |
| --- | --- |
| `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` | Sign in, sign out, who am I |
| `POST /documents` | Upload one or more files |
| `GET /documents` | List documents, and search by words |
| `GET /search/semantic` | Search documents by meaning |
| `GET /documents/{id}` | Status, progress and details |
| `GET /documents/{id}/file` | The file as it was uploaded. `download=true` saves it instead of showing it. |
| `GET /documents/{id}/pages` | Text, page by page |
| `GET /documents/{id}/invoices` | Invoices as structured data |
| `GET /documents/{id}/pages/{page_number}/invoices` | For spreadsheets: the titles of the columns, the rows of each invoice, and the cells that need a check |
| `GET /documents/{id}/history` | What happened to the document, and who asked for it |
| `GET /documents/{id}/corrections` | Every correction in a document, newest first |
| `POST /documents/{id}/reprocess` | Process a failed or doubtful document again |
| `POST /documents/{id}/extraction` | Only find the invoices again |
| `POST /documents/{id}/validation` | Only check the invoices again |
| `GET /invoices`, `GET /invoices/{id}` | Search invoices, or read one |
| `POST /invoices/{id}/corrections` | Correct or confirm values |
| `GET /invoices/{id}/corrections` | Every correction of an invoice |
| `POST /invoices/{id}/acceptances` | Accept findings as they are |
| `DELETE /invoices/{id}/acceptances/{acceptance_id}` | Take that back |
| `GET /validations`, `GET /verifications`, `GET /verifications/summary` | See [validation](validation.md) |
| `GET /statistics` | Counts by status, pages waiting for semantic search, and processing times |
| `GET /health`, `GET /health/live` | Whether the system runs |

Uploading, processing again and correcting answer at once and do the slow part in the background.
Ask `GET /documents/{id}` until `status` is no longer `queued` or `processing`.

## Searching

`GET /documents` takes these filters, alone or together:

| Filter | Finds |
| --- | --- |
| `q` | Documents with all these words on one page, or in the file name. The first letters of a word are enough, from three letters on. `20417` finds `INV-20417`. |
| `status`, `file_type` | Documents in this state or of this kind |
| `invoice_number`, `supplier` | A part of the number or name, in capital or small letters |
| `date_from`, `date_to` | Invoice dates in this period, both days included |
| `validation_status` | `valid`, `needs_review` or `invalid` |

The last three rows are about invoices, and one invoice has to fit all of them. `GET /invoices` takes
the same three rows and returns the invoices themselves. With `q`, each document shows up to three
pages with the text around the first word.

Each document in a list has `invoices`: how many there are, their worst validation status, the first
`problem`, and the main values if there is `only` one invoice.

Example: <http://localhost:8000/api/v1/documents?q=invoice&date_from=2026-01-01>

### By meaning

`GET /search/semantic` finds documents about something, whatever words they use. `q` is a short
description in English, and the other filters are the same. The closest document comes first, with up to
three `passages` that say on which page or sheet the match is.

Example: <http://localhost:8000/api/v1/search/semantic?q=office%20furniture>

Every indexed document gets a place in the order, so the last ones have little to do with the
question. `similarity` compares results with each other and is not a percentage: good matches are often
only 0.2 to 0.5. See [search](search.md).

## Correcting

```json
POST /invoices/{id}/corrections
{
  "fields": {"total": "1437.50", "customer_name": null},
  "line_items": [{"position": 2, "quantity": "3"}],
  "reason": "The scan was misread."
}
```

- Send only what changes. `null` means that the document does not show the value.
- Send the same value again to confirm a field that is `uncertain`.
- Amounts are written like `1437.50`, dates like `2026-11-03`, currencies like `USD`.
- The invoice is checked and compared again with the new values, without the language model.

The extracted value is never overwritten. The field then has the state `corrected`, and `correction`
shows the extracted value, who changed it, when and why.

Reading a document again creates new invoices without corrections. If a person corrected or accepted
something, `reprocess` and `extraction` therefore refuse with `corrections_would_be_lost` until you add
`discard_corrections=true`. The old invoices and corrections stay in the database.

## Accepting a finding

Some findings are right and still no mistake: a discount, for example, makes the total differ from
subtotal plus tax. A person can accept them:

```json
POST /invoices/{id}/acceptances
{"finding_ids": ["..."], "reason": "A discount is included."}
```

The ids are in `findings` of `GET /validations`. An accepted finding stays in the list, with
`acceptance` saying who accepted it, when and why, but no longer counts for the status of the invoice
and the document. If the checks run again and say the same, it stays accepted. If a value in it has
changed, it is a new finding and needs a new look. Both accepting and taking back are in the history.

## Answers

Lists have one shape, with `page` and `page_size` (100 at most) as parameters:

```json
{"items": [], "page": 1, "page_size": 20, "total": 0}
```

So do errors. `code` never changes, `message` is for people:

```json
{"error": {"code": "document_not_found", "message": "There is no document with this id.", "details": null}}
```

| Status | Meaning |
| --- | --- |
| 200, 201, 202, 204 | Done; created; accepted, the work follows in the background; done, no answer |
| 401 | Not signed in, or a wrong password |
| 403 | A `viewer` tried to change something, or the request came from an unknown website |
| 404 | No document or invoice with this id |
| 409 | Not possible in the present state of the document |
| 413, 422 | Too large; not valid |
| 429 | Too many failed sign-ins |

## Known limits

- Line items can be corrected, but not added or removed.
- Both kinds of search look at the text of the document, so they do not find corrected values. The
  filters do.
- Only the first 200,000 characters of a page can be found with `q`.
