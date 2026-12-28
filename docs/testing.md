# Automated tests

Run them with the system started:

```powershell
docker compose exec api pytest
docker compose run --rm --build web-checks
```

They need no key and no internet: a stand-in gives prepared answers in place of the language model.
How well the real model reads is measured by the [evaluation](evaluation.md) instead. The database
tests use a separate database, `document_intelligence_test`.

## What is tested where

All paths start with `backend/tests/`.

| Area of the assignment | Tests |
| --- | --- |
| PDF with text, scanned PDF, 1,000 pages | `unit/test_pdf.py` |
| Image OCR: poor, turned and sideways scans | `unit/test_image.py` |
| Excel and CSV | `unit/test_spreadsheet.py` |
| AI extraction | `unit/test_extract_from_text.py`, `unit/test_extract_from_sheet.py`, `unit/test_values.py`, `integration/test_invoice_extraction.py` |
| JSON schema of the answers | `unit/test_llm.py` |
| Financial validation | `unit/test_validation.py`, `integration/test_validation.py` |
| Duplicates and comparing documents | `unit/test_verification.py`, `integration/test_validation.py` |
| API endpoints, sign-in | `integration/test_documents_api.py`, `integration/test_authentication.py` |
| Background jobs: retries, lost jobs, one worker for each job | `integration/test_jobs.py` |
| Queue messages, worker tasks and scheduler | `integration/test_workflow.py` |
| Failed and damaged documents | `unit/test_file_validation.py`, `unit/test_pdf.py`, `integration/test_documents_api.py` |
| Corrections and accepted findings | `integration/test_corrections.py`, `integration/test_acceptances.py` |
| Search by words and by meaning | `integration/test_search.py`, `integration/test_semantic_search.py` |
| The whole way from upload to correction | `integration/test_workflow.py` |
| The evaluation itself | `unit/test_evaluation.py`, `integration/test_evaluation.py` |

The tests of the web application are in `frontend/tests`.

## Results

| Suite | Result | Measured |
| --- | --- | --- |
| Backend | 432 passed, 0 failed | 2026-12-28, Linux without Docker, PostgreSQL 16 |
| Lines of `backend/app` that the tests run | 97% | the same run |
| Web application | 86 passed, 0 failed | 2026-12-28, with task 6; not changed since |

Not covered: a real Redis and a real language model. The tests replace both. Handwritten documents
are not supported and not tested.
