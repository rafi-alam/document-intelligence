# Document Intelligence

Reads business documents (PDF, JPG, PNG, TIFF, XLSX, XLS, CSV), finds the invoices in them with a
language model, checks them, and compares them with each other. The results are structured data.

## Progress by assignment task

| Task | State |
| --- | --- |
| 1. Document processing | Built |
| 2. AI information extraction | Built |
| 3. Data validation | Built, with PDF to PDF and PDF to Excel comparison |
| 4. Backend API | Built, with sign-in, search, manual corrections and reprocessing |
| 5. Database and search | Built: keyword search, filters and semantic search |
| 6. Frontend | Built: overview, upload, documents, review, corrections, comparisons, history and search |
| 7. Testing and evaluation | Built: automated tests and an evaluation on 54 labelled documents, with 98.7% of header fields correct ([results](docs/evaluation.md)) |

The system listens only on your own computer. Before putting it on a network, add HTTPS in front of
it.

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

Open <http://localhost:3000> and sign in. To try it:

1. Choose **Upload** and drop some files, or choose them. Each shows its progress.
2. When a file is done, choose **Review** or **Open** beside it.
3. Select a value to see where it is in the document. Correct what is wrong, or accept a problem as
   it is and say why.
4. **Documents** lists everything, with filters. **Search** finds documents by meaning or by exact
   words. New documents can be found by meaning after about half a minute.

How the pages work is described in [Web application](docs/frontend.md). Everything can also be done
without them, on the API page <http://localhost:8000/docs>. See [API](docs/api.md).

Documents that were uploaded before the key was set have the button **Find invoices**.

| To do this | Run |
| --- | --- |
| See what is running | `docker compose ps -a` |
| Read the worker's log | `docker compose logs worker --tail 50` |
| Stop, and keep the data | `docker compose down` |
| Apply changed code | `docker compose up --build --detach --wait` |
| Set a new password | `docker compose exec api python -m app.cli set-password rafi` |

In `docker compose ps -a`, `migrate` should say `Exited (0)`. It sets up the database and stops.

If a port is already in use, change `API_PORT`, `WEB_PORT` or `DATABASE_PORT` in `.env`
and start again. After changing `WEB_PORT`, set the same port in `CORS_ORIGINS`.

## Run the tests

With the system started:

```powershell
docker compose exec api pytest
```

The tests use a separate database, so they do not touch your documents. The web application has its
own tests:

```powershell
docker compose run --rm --build web-checks
```

What they cover is listed in [Automated tests](docs/testing.md).

## Measure the accuracy

This reads 54 made-up documents with the language model from `.env` and compares the results with the
right answers. It takes about 10 minutes and uses about 60 of the free requests:

```powershell
docker compose exec api python -m evaluation
```

The report appears in `backend/evaluation/results`. See [Evaluation](docs/evaluation.md).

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
  evaluation/     test documents with right answers, and measuring; not part of the application
  migrations/     database changes, in order
  tests/
    unit/         readers, file checks, extraction, validation, comparison, vectors
    integration/  API, jobs and database together
frontend/
  src/
    app/          addresses of the pages
    features/     one folder for each part, such as upload, review and search
    components/   buttons, fields and other shared parts
    api/          calls to the backend, and their types
    format/       amounts, dates and codes, written for people
  tests/          same folders as src
docs/             architecture, API, web application, extraction, validation, search, database, tests
```

## More

- [Architecture](docs/architecture.md)
- [API: sign-in, endpoints, search and corrections](docs/api.md)
- [Web application: pages, folders and development](docs/frontend.md)
- [How invoices are extracted](docs/extraction.md)
- [How invoices are checked and compared](docs/validation.md)
- [Search by words and by meaning](docs/search.md)
- [Database](docs/database.md)
- [Automated tests](docs/testing.md)
- [Evaluation: accuracy and speed](docs/evaluation.md)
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
docker compose exec api alembic revision --autogenerate --rev-id 0007 -m "describe the change"
docker compose cp api:/srv/backend/migrations/versions/. backend/migrations/versions/
```
