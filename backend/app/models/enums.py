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


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
