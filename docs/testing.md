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

| Suite | Result |
| --- | --- |
| Backend | 432 passed, 0 failed, 0 skipped |
| Lines of `backend/app` that the tests run | 97% |
| Web application | 86 passed, 0 failed, 0 skipped. Style and type checks pass too. |

Measured on 2026-12-28 with commit `07ff172`, on Linux without Docker, with PostgreSQL 16. The
developer also ran the backend tests in Docker on a Windows PC, where they passed.

| Test file | Passed | Failed |
| --- | --- | --- |
| `backend/tests/unit/test_corrections.py` | 13 | 0 |
| `backend/tests/unit/test_embedding.py` | 3 | 0 |
| `backend/tests/unit/test_evaluation.py` | 18 | 0 |
| `backend/tests/unit/test_extract_from_sheet.py` | 8 | 0 |
| `backend/tests/unit/test_extract_from_text.py` | 20 | 0 |
| `backend/tests/unit/test_file_validation.py` | 24 | 0 |
| `backend/tests/unit/test_image.py` | 16 | 0 |
| `backend/tests/unit/test_llm.py` | 16 | 0 |
| `backend/tests/unit/test_passages.py` | 8 | 0 |
| `backend/tests/unit/test_passwords.py` | 2 | 0 |
| `backend/tests/unit/test_pdf.py` | 12 | 0 |
| `backend/tests/unit/test_spreadsheet.py` | 18 | 0 |
| `backend/tests/unit/test_text.py` | 5 | 0 |
| `backend/tests/unit/test_validation.py` | 32 | 0 |
| `backend/tests/unit/test_values.py` | 63 | 0 |
| `backend/tests/unit/test_verification.py` | 40 | 0 |
| `backend/tests/integration/test_acceptances.py` | 8 | 0 |
| `backend/tests/integration/test_authentication.py` | 15 | 0 |
| `backend/tests/integration/test_corrections.py` | 11 | 0 |
| `backend/tests/integration/test_documents_api.py` | 11 | 0 |
| `backend/tests/integration/test_evaluation.py` | 2 | 0 |
| `backend/tests/integration/test_invoice_extraction.py` | 10 | 0 |
| `backend/tests/integration/test_jobs.py` | 7 | 0 |
| `backend/tests/integration/test_migrations.py` | 1 | 0 |
| `backend/tests/integration/test_search.py` | 31 | 0 |
| `backend/tests/integration/test_semantic_search.py` | 13 | 0 |
| `backend/tests/integration/test_validation.py` | 19 | 0 |
| `backend/tests/integration/test_workflow.py` | 6 | 0 |
| **Backend** | **432** | **0** |
| `frontend/tests/api/client.test.ts` | 6 | 0 |
| `frontend/tests/features/draft.test.ts` | 3 | 0 |
| `frontend/tests/features/find-in-page.test.ts` | 6 | 0 |
| `frontend/tests/features/highlight.test.tsx` | 5 | 0 |
| `frontend/tests/features/invoice-fields.test.tsx` | 8 | 0 |
| `frontend/tests/features/next-page.test.ts` | 8 | 0 |
| `frontend/tests/features/problem-panel.test.tsx` | 5 | 0 |
| `frontend/tests/features/progress.test.ts` | 2 | 0 |
| `frontend/tests/features/sheet-view.test.tsx` | 3 | 0 |
| `frontend/tests/features/sign-in.test.tsx` | 2 | 0 |
| `frontend/tests/features/upload.test.tsx` | 2 | 0 |
| `frontend/tests/features/value-rows.test.ts` | 8 | 0 |
| `frontend/tests/format/values.test.ts` | 17 | 0 |
| `frontend/tests/format/words.test.ts` | 11 | 0 |
| **Web application** | **86** | **0** |

Not covered: a real Redis and a real language model. The tests replace both. Handwritten documents
are not supported and not tested.
