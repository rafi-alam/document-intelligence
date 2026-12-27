# Document Intelligence

Reads business documents (PDF, JPG, PNG, TIFF, XLSX, XLS, CSV), finds the invoices in them with a
language model, checks them, and compares them with each other. The results are structured data.

## Progress by assignment task

| Task | State |
| --- | --- |
| 1. Document processing | Built |
| 2. AI information extraction | Built; accuracy not measured yet (task 7) |
| 3. Data validation | Built, with PDF to PDF and PDF to Excel comparison |
| 4. Backend API | Built, with sign-in, search, manual corrections and reprocessing |
| 5. Database and search | Built: keyword search, filters and semantic search |
| 6. Frontend | Not started; use the API page below for now |
| 7. Testing and evaluation | Tests for tasks 1 to 5 exist; the evaluation is not started |

The API listens only on your own computer. Before putting it on a network, add HTTPS in front of it.

## Start it (Windows PowerShell)

You need Docker Desktop, and it must be running.

```powershell
cd "D:\Work - Personal\Projects\document-intelligence"
Copy-Item .env.example .env
notepad .env
```

In Notepad, replace `change-this-password` with a password of your own (letters and digits only),
save and close. Do this before the first start: the database keeps the password that it was
created with.

To find invoices, also set `GEMINI_API_KEY` to a key from
[Google AI Studio](https://aistudio.google.com/apikey). Without it, documents are only turned into
text. **Use sample invoices only on the free tier:** Google may use what is sent there to improve
its products. Then:

```powershell
docker compose up --build --detach --wait
```

The first start downloads and builds everything, so it can take several minutes. Then create your
user, once. It asks for a password of at least 12 characters. Nothing appears while you type it:

```powershell
docker compose exec api python -m app.cli create-user rafi
```

Open <http://localhost:8000/docs>. To try it:

1. Choose **Authorize** at the top right, enter the user name and password, leave the other boxes
   empty, choose **Authorize** again and then **Close**.
2. Open **POST /api/v1/documents**, choose **Try it out**, choose a file and
   choose **Execute**. **Add string item** adds room for another file.
3. Copy the `id` of a document from the answer.
4. Open **GET /api/v1/documents/{document_id}**, paste the id and execute. `status` moves from
   `queued` to `processing` to `completed`, `needs_review` or `failed`.
5. Open **GET /api/v1/documents/{document_id}/pages** the same way to see the text.
6. Open **GET /api/v1/documents/{document_id}/invoices** to see the invoices.
7. Open <http://localhost:8000/api/v1/validations> in the browser to see what the checks found in
   every invoice, and <http://localhost:8000/api/v1/verifications> to see invoices that appear in
   more than one place. No id is needed.
8. Open **POST /api/v1/invoices/{invoice_id}/corrections** to correct a value. The `id` of an
   invoice is in <http://localhost:8000/api/v1/invoices>.

9. Open <http://localhost:8000/api/v1/search/semantic?q=office%20furniture> to search by meaning.
   Replace the words after `q=` with your own. New documents can be found this way after about half a
   minute.

Searching and correcting are described in [API](docs/api.md).

For documents that were uploaded before the key was set, run
**POST /api/v1/documents/{document_id}/extraction** once.

| To do this | Run |
| --- | --- |
| See what is running | `docker compose ps -a` |
| Read the worker's log | `docker compose logs worker --tail 50` |
| Stop, and keep the data | `docker compose down` |
| Apply changed code | `docker compose up --build --detach --wait` |
| Set a new password | `docker compose exec api python -m app.cli set-password rafi` |

In `docker compose ps -a`, `migrate` should say `Exited (0)`. It sets up the database and stops.

If a port is already in use, change `API_PORT` or `DATABASE_PORT` in `.env` and start again.

## Run the tests

With the system started:

```powershell
docker compose exec api pytest
```

The tests use a separate database, so they do not touch your documents.

## Folder structure

```text
backend/
  app/
    api/          HTTP: routes, sign-in check and what the routes depend on
    core/         settings, logging, errors, passwords, request limits
    db/           database connection
    extraction/   finding invoices: prompts, language model, checks
    models/       database tables
    processing/   readers for each file type, and OCR
    schemas/      shapes of requests and responses
    semantic/     text to vectors, for search by meaning
    services/     the work: upload, storage, jobs, search, corrections, users
    validation/   checks on one invoice
    verification/ matching and comparing two invoices
    workers/      background queue
    cli.py        managing users from the command line
  migrations/     database changes, in order
  tests/
    unit/         readers, file checks, extraction, validation, comparison, vectors
    integration/  API, jobs and database together
docs/             architecture, API, extraction, validation, search and database notes
```

## More

- [Architecture](docs/architecture.md)
- [API: sign-in, endpoints, search and corrections](docs/api.md)
- [How invoices are extracted](docs/extraction.md)
- [How invoices are checked and compared](docs/validation.md)
- [Search by words and by meaning](docs/search.md)
- [Database](docs/database.md)
- [Use of AI in development](docs/ai-disclosure.md)

## For developers

Edit `backend/requirements.in`, then regenerate the pinned versions with
[uv](https://docs.astral.sh/uv/), from the `backend` folder:

```powershell
uv pip compile --universal --python-version 3.13 --no-header requirements.in -o requirements.txt
uv pip compile --universal --python-version 3.13 --no-header requirements-dev.in -o requirements-dev.txt
```

After changing a table in `app/models`, create a migration and copy it out of the container:

```powershell
docker compose exec api alembic revision --autogenerate --rev-id 0006 -m "describe the change"
docker compose cp api:/srv/backend/migrations/versions/. backend/migrations/versions/
```
