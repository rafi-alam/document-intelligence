"""All tables. Importing this package registers them on Base.metadata."""

from app.models.document import Document, DocumentPage, ProcessingEvent, ProcessingJob

__all__ = ["Document", "DocumentPage", "ProcessingEvent", "ProcessingJob"]
