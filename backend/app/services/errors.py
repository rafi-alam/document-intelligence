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


class CorrectionsWouldBeLostError(Exception):
    """Reading the document again replaces invoices that a person corrected or accepted."""


class InvoiceNotFoundError(Exception):
    pass


class LineItemNotFoundError(Exception):
    def __init__(self, position: int) -> None:
        super().__init__(position)
        self.position = position


class NothingToCorrectError(Exception):
    """Every given value is already the one in force."""


class FindingNotFoundError(Exception):
    """The checks ran again since, or the finding belongs to another invoice."""


class AcceptanceNotFoundError(Exception):
    pass


class DocumentBusyError(Exception):
    pass


class FileMissingError(Exception):
    """The document is known, but its file is not on the disk."""


class InvalidCredentialsError(Exception):
    pass


class TooManyAttemptsError(Exception):
    pass


class InvalidUserError(Exception):
    """The message says what is wrong and may be shown."""
