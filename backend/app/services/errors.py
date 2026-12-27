"""Failures that services report. The API layer turns them into HTTP responses."""


class DocumentNotFoundError(Exception):
    pass


class ReprocessNotAllowedError(Exception):
    pass


class ExtractionNotAllowedError(Exception):
    """The document is being processed, or its text was never read."""


class LlmNotConfiguredError(Exception):
    pass


class ValidationNotAllowedError(Exception):
    """The document is being processed, or no invoices were extracted from it."""
