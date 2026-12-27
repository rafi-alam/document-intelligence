# Database

These are the tables of tasks 1 and 2. Tasks 3 to 5 will add validation results, corrections and
search data in their own migrations.

```mermaid
erDiagram
    documents ||--o{ document_pages : has
    documents ||--o{ processing_jobs : has
    documents ||--o{ processing_events : has
    processing_jobs |o--o{ processing_events : causes
    documents ||--o{ extractions : has
    extractions ||--o{ extraction_calls : records
    extractions ||--o{ invoices : finds
    documents ||--o{ invoices : has
    invoices ||--o{ line_items : has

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
        bool text_requires_review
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
        string job_type "text_extraction, invoice_extraction"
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
    extractions {
        uuid id PK
        uuid document_id FK
        bool is_current "the run that is shown, one for each document"
        string model_name
        string prompt_version
        int invoice_count
        timestamptz created_at
        timestamptz finished_at "null while unfinished"
    }
    extraction_calls {
        uuid id PK
        uuid extraction_id FK
        string prompt_sha256 "unique within a run"
        text answer "exactly as given"
        int input_tokens
        int output_tokens
        int duration_ms
        timestamptz created_at
    }
    invoices {
        uuid id PK
        uuid document_id FK
        uuid extraction_id FK
        int position "order in the document"
        string invoice_number
        date invoice_date
        text supplier_name
        text customer_name
        string currency "ISO code"
        numeric subtotal
        numeric tax
        numeric total
        jsonb field_details "state, printed text, reason and source of each field"
        bool requires_review
        timestamptz created_at
    }
    line_items {
        uuid id PK
        uuid invoice_id FK
        int position
        text description
        numeric quantity
        numeric unit_price
        numeric tax
        numeric line_total
        jsonb field_details
    }
```

A partial unique index allows only one queued or running job of each type per document.

Rows in `invoices` and `line_items` are what the system read and are never changed. Running the
extraction again adds a new run and keeps the old one.
