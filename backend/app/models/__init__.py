"""All tables. Importing this package registers them on Base.metadata."""

from app.models.acceptance import FindingAcceptance
from app.models.correction import Correction
from app.models.document import Document, DocumentPage, ProcessingEvent, ProcessingJob
from app.models.invoice import Extraction, ExtractionCall, Invoice, LineItem
from app.models.passage import PagePassage
from app.models.user import SignInAttempt, User, UserSession
from app.models.validation import InvoiceValidation, ValidationFinding, Verification

__all__ = [
    "Correction",
    "Document",
    "DocumentPage",
    "Extraction",
    "ExtractionCall",
    "FindingAcceptance",
    "Invoice",
    "InvoiceValidation",
    "LineItem",
    "PagePassage",
    "ProcessingEvent",
    "ProcessingJob",
    "SignInAttempt",
    "User",
    "UserSession",
    "ValidationFinding",
    "Verification",
]
