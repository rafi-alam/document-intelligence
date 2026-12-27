"""Allowed values for status and type columns."""

from enum import StrEnum


class FileType(StrEnum):
    PDF = "pdf"
    IMAGE = "image"
    SPREADSHEET = "spreadsheet"
    CSV = "csv"


class DocumentStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"


class TextSource(StrEnum):
    DIGITAL = "digital"
    EMBEDDED_OCR = "embedded_ocr"  # Hidden text that a scanner added to its PDF.
    OCR = "ocr"
    SPREADSHEET = "spreadsheet"


class JobType(StrEnum):
    TEXT_EXTRACTION = "text_extraction"
    INVOICE_EXTRACTION = "invoice_extraction"
    VALIDATION = "validation"
    # Prepares the text for semantic search. The document is finished without it.
    SEARCH_INDEXING = "search_indexing"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class FieldState(StrEnum):
    """How sure the system is about one field."""

    FOUND = "found"
    MISSING = "missing"  # The document does not show it.
    UNREADABLE = "unreadable"  # It is there, but cannot be read.
    UNCERTAIN = "uncertain"  # A person has to check it.
    CORRECTED = "corrected"  # A person entered or confirmed it. Never stored with the invoice.


class ValidationStatus(StrEnum):
    """Outcome of all checks on one invoice."""

    VALID = "valid"
    NEEDS_REVIEW = "needs_review"  # Nothing is proven wrong, but a person has to look.
    INVALID = "invalid"  # At least one error.


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class ValidationRule(StrEnum):
    """What a finding is about. This is the error type that the API returns."""

    MISSING_FIELD = "missing_field"
    UNCONFIRMED_FIELD = "unconfirmed_field"
    MIXED_SIGNS = "mixed_signs"
    ZERO_TOTAL = "zero_total"
    FUTURE_DATE = "future_date"
    CURRENCY_MISMATCH = "currency_mismatch"
    LINE_TOTAL_MISMATCH = "line_total_mismatch"
    SUBTOTAL_MISMATCH = "subtotal_mismatch"
    TAX_MISMATCH = "tax_mismatch"
    TAX_RATE_UNUSUAL = "tax_rate_unusual"
    TOTAL_MISMATCH = "total_mismatch"
    DUPLICATE_INVOICE = "duplicate_invoice"
    DUPLICATE_INVOICE_NUMBER = "duplicate_invoice_number"
    POSSIBLE_DUPLICATE = "possible_duplicate"
    CROSS_DOCUMENT_MISMATCH = "cross_document_mismatch"
    UNCERTAIN_MATCH = "uncertain_match"


class VerificationKind(StrEnum):
    """What was compared. A "document" is a PDF or an image."""

    DOCUMENT_TO_DOCUMENT = "document_to_document"
    DOCUMENT_TO_SPREADSHEET = "document_to_spreadsheet"
    SPREADSHEET_TO_SPREADSHEET = "spreadsheet_to_spreadsheet"


class MatchStatus(StrEnum):
    MATCHED = "matched"
    POSSIBLE = "possible"  # A person has to say whether these are the same invoice.


class ComparisonStatus(StrEnum):
    MATCH = "match"
    SIMILAR = "similar"  # Names that are written differently.
    MISMATCH = "mismatch"
    MISSING_IN_A = "missing_in_a"
    MISSING_IN_B = "missing_in_b"
    MISSING_IN_BOTH = "missing_in_both"


class UserRole(StrEnum):
    VIEWER = "viewer"  # Can look at everything and change nothing.
    EDITOR = "editor"  # Can also upload, correct and process documents again.
