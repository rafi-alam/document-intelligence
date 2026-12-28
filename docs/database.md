# Database

These are all tables. Vectors for semantic search use the pgvector extension of PostgreSQL.

```mermaid
erDiagram
    documents ||--o{ document_pages : has
    document_pages ||--o{ page_passages : "is cut into"
    documents ||--o{ page_passages : has
    documents ||--o{ processing_jobs : has
    documents ||--o{ processing_events : has
    processing_jobs |o--o{ processing_events : causes
    documents ||--o{ extractions : has
    extractions ||--o{ extraction_calls : records
    extractions ||--o{ invoices : finds
    documents ||--o{ invoices : has
    invoices ||--o{ line_items : has
    invoices ||--o| invoice_validations : "is checked in"
    invoice_validations ||--o{ validation_findings : has
    invoices ||--o{ verifications : "is A or B in"
    verifications |o--o{ validation_findings : causes
    invoices ||--o{ corrections : "is corrected by"
    line_items |o--o{ corrections : "is corrected by"
    users |o--o{ corrections : makes
    invoices ||--o{ finding_acceptances : has
    users |o--o{ finding_acceptances : makes
    users |o--o{ processing_events : "asks for"
    users ||--o{ user_sessions : has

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
        tsvector search_vector "words of the text, for keyword search"
        float ocr_confidence "0 to 1, OCR only"
        string sheet_name "spreadsheets only"
        jsonb table_rows "spreadsheets only, with row and column"
        jsonb warnings
        bool requires_review
        timestamptz indexed_at "null until semantic search can find it"
        timestamptz created_at
    }
    page_passages {
        uuid page_id PK, FK
        int position PK
        uuid document_id FK
        int start_offset "in the content of the page"
        int end_offset
        halfvec embedding "384 numbers that stand for the meaning"
    }
    processing_jobs {
        uuid id PK
        uuid document_id FK
        string job_type "text_extraction, invoice_extraction, validation, search_indexing"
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
        uuid user_id FK "null for what the system did"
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
    invoice_validations {
        uuid invoice_id PK, FK
        string status "valid, needs_review, invalid"
        jsonb checks "passed, failed or not_checked for each sum"
        string number_key "simplified number, to find copies"
        text supplier_key "simplified name"
        date invoice_date "as checked, corrections included"
        numeric total "as checked, corrections included"
        timestamptz created_at
    }
    validation_findings {
        uuid id PK
        uuid invoice_id FK
        uuid verification_id FK "if a comparison found it"
        int position
        string rule
        string severity "info, warning, error"
        string field
        int line_item
        text description
        text expected_value
        text actual_value
        jsonb source_references
        bool requires_review
    }
    verifications {
        uuid id PK
        string kind "document or spreadsheet, on each side"
        uuid invoice_a_id FK
        uuid invoice_b_id FK
        string match_status "matched, possible"
        jsonb match_criteria
        jsonb comparisons "one entry for each field"
        bool requires_review
        timestamptz created_at
    }
    corrections {
        uuid id PK
        uuid invoice_id FK
        uuid line_item_id FK "null for a field of the invoice"
        string field
        text previous_value
        text corrected_value
        text reason
        bool is_current "the one in force, one for each field"
        uuid user_id FK
        timestamptz created_at
    }
    finding_acceptances {
        uuid id PK
        uuid invoice_id FK
        string rule "this and the next five: what the finding said"
        string field
        int line_item
        text description
        text expected_value
        text actual_value
        text reason
        bool is_current "false once a person took it back"
        uuid user_id FK
        timestamptz created_at
    }
    users {
        uuid id PK
        string username UK
        string password_hash
        string role "viewer, editor"
        bool is_active
        timestamptz created_at
    }
    user_sessions {
        uuid id PK
        uuid user_id FK
        string token_sha256 UK
        timestamptz created_at
        timestamptz expires_at
    }
    sign_in_attempts {
        uuid id PK
        string username "as typed, may not exist"
        timestamptz created_at
    }
```

A partial unique index allows only one queued or running job of each type per document.

Rows in `invoices` and `line_items` are what the system read and are never changed. Running the
extraction again adds a new run and keeps the old one.

A corrected value is a row in `corrections`, and changing it again adds another row. Code reads values
with `Invoice.current_value`, which gives the corrected value if there is one.

`page_passages` also follows from other data and can be built again at any time. See
[search](search.md).

Results of the checks are the opposite of invoices: they follow from the invoices and the settings, so
checking again replaces them. The history of a document records each time it was checked.

Because findings are replaced, `finding_acceptances` does not point to one. It repeats what the finding
said, and a finding that says the same after the next check counts as accepted too.
