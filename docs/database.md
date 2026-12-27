# Database

These are the tables that task 1 uses. Tasks 2 to 5 will add invoices, line items, validation
results, corrections and search data in their own migrations.

```mermaid
erDiagram
    documents ||--o{ document_pages : has
    documents ||--o{ processing_jobs : has
    documents ||--o{ processing_events : has
    processing_jobs |o--o{ processing_events : causes

    documents {
        uuid id PK
        string original_filename
        string file_type "pdf, image, spreadsheet, csv"
        string mime_type
        bigint size_bytes
        string sha256 UK "same file is stored once"
        string storage_key UK
        string status "queued, processing, completed, needs_review, failed"
        int page_count
        jsonb file_metadata
        jsonb warnings
        string error_code
        text error_message
        timestamptz created_at
        timestamptz updated_at
        timestamptz processed_at
    }
    document_pages {
        uuid id PK
        uuid document_id FK
        int page_number "unique within a document"
        string text_source "digital, embedded_ocr, ocr, spreadsheet"
        text content
        float ocr_confidence "0 to 1, OCR only"
        string sheet_name "spreadsheets only"
        jsonb table_rows "spreadsheets only, with row and column"
        jsonb warnings
        bool requires_review
        timestamptz created_at
    }
    processing_jobs {
        uuid id PK
        uuid document_id FK
        string job_type
        string status "queued, running, succeeded, failed"
        int attempts
        int progress_current
        int progress_total
        string error_code
        text error_message
        timestamptz created_at
        timestamptz heartbeat_at "last sign of progress"
        timestamptz started_at
        timestamptz finished_at
    }
    processing_events {
        uuid id PK
        uuid document_id FK
        uuid job_id FK
        string event_type
        text message
        jsonb details
        timestamptz created_at
    }
```

A partial unique index allows only one queued or running job of each type per document.
