# Document Intelligence

Reads business documents (PDF, JPG, PNG, TIFF, XLSX, XLS, CSV) and turns them into text and tables
that later steps can extract invoice data from.

## Progress by assignment task

| Task | State |
| --- | --- |
| 1. Document processing | Built |
| 2. AI information extraction | Not started |
| 3. Data validation | Not started |
| 4. Backend API | Upload, status, pages, history and reprocessing exist; the rest is not started |
| 5. Database and search | Tables for task 1 exist; the rest is not started |
| 6. Frontend | Not started; use the API page below for now |
| 7. Testing and evaluation | Tests for task 1 exist; the evaluation is not started |

There is no sign-in yet. The API therefore listens only on your own computer.

## Start it (Windows PowerShell)

You need Docker Desktop, and it must be running.

```powershell
cd "D:\Work - Personal\Projects\document-intelligence"
Copy-Item .env.example .env
notepad .env
```

In Notepad, replace `change-this-password` with a password of your own (letters and digits only),
save and close. Do this before the first start: the database keeps the password that it was
created with. Then:

```powershell
docker compose up --build --detach --wait
```

The first start downloads and builds everything, so it can take several minutes. Then open
<http://localhost:8000/docs>. To try it:

1. Open **POST /api/v1/documents**, choose **Try it out**, choose a file and
   choose **Execute**. **Add string item** adds room for another file.
2. Copy the `id` of a document from the answer.
3. Open **GET /api/v1/documents/{document_id}**, paste the id and execute. `status` moves from
   `queued` to `processing` to `completed`, `needs_review` or `failed`.
4. Open **GET /api/v1/documents/{document_id}/pages** the same way to see the text.

| To do this | Run |
| --- | --- |
| See what is running | `docker compose ps -a` |
| Read the worker's log | `docker compose logs worker --tail 50` |
| Stop, and keep the data | `docker compose down` |
| Apply changed code | `docker compose up --build --detach --wait` |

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
    api/          HTTP: routes and what they depend on
    core/         settings, logging, errors, request limits
    db/           database connection
    models/       database tables
    processing/   readers for each file type, and OCR
    schemas/      shapes of requests and responses
    services/     the rules: upload, storage, jobs
    workers/      background queue
  migrations/     database changes, in order
  tests/
    unit/         readers and file checks
    integration/  API, jobs and database together
docs/             architecture and database notes
```

## More

- [Architecture](docs/architecture.md)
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
docker compose exec api alembic revision --autogenerate --rev-id 0002 -m "describe the change"
docker compose cp api:/srv/backend/migrations/versions/. backend/migrations/versions/
```
