"""Saves that a person accepted a finding as it is, so that it no longer counts as a problem."""

import uuid
from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Document,
    FindingAcceptance,
    InvoiceValidation,
    ProcessingEvent,
    ValidationFinding,
)
from app.models.acceptance import FINDING_IDENTITY
from app.models.enums import DocumentStatus
from app.services.errors import (
    AcceptanceNotFoundError,
    DocumentBusyError,
    FindingNotFoundError,
)
from app.services.search import SearchService
from app.services.validation import refresh_status
from app.services.verification import lock_comparisons

_SETTLED = (DocumentStatus.COMPLETED, DocumentStatus.NEEDS_REVIEW)


class AcceptanceService:
    def __init__(self, session: Session, user_id: uuid.UUID) -> None:
        self._session = session
        self._user_id = user_id

    def accept(
        self, invoice_id: uuid.UUID, finding_ids: Collection[uuid.UUID], reason: str
    ) -> tuple[InvoiceValidation, str]:
        """Returns the new outcome and the name of the file. Accepting twice changes nothing."""
        validation, document = self._open(invoice_id)
        findings = self._session.scalars(
            select(ValidationFinding).where(
                ValidationFinding.invoice_id == invoice_id, ValidationFinding.id.in_(finding_ids)
            )
        ).all()
        if len(findings) != len(set(finding_ids)):
            raise FindingNotFoundError
        new = [finding for finding in findings if validation.acceptance_of(finding) is None]
        if new:
            self._session.add_all(
                FindingAcceptance(
                    **{name: getattr(finding, name) for name in FINDING_IDENTITY},
                    reason=reason,
                    user_id=self._user_id,
                )
                for finding in new
            )
            descriptions = " ".join(finding.description for finding in new)
            self._finish(document, "findings_accepted", f"Accepted as it is: {descriptions}")
        return self._read(invoice_id), document.original_filename

    def withdraw(
        self, invoice_id: uuid.UUID, acceptance_id: uuid.UUID
    ) -> tuple[InvoiceValidation, str]:
        _, document = self._open(invoice_id)
        acceptance = self._session.scalar(
            select(FindingAcceptance).where(
                FindingAcceptance.id == acceptance_id,
                FindingAcceptance.invoice_id == invoice_id,
                FindingAcceptance.is_current,
            )
        )
        if acceptance is None:
            raise AcceptanceNotFoundError
        acceptance.is_current = False
        self._finish(
            document, "acceptance_withdrawn", f"No longer accepted: {acceptance.description}"
        )
        return self._read(invoice_id), document.original_filename

    def _open(self, invoice_id: uuid.UUID) -> tuple[InvoiceValidation, Document]:
        """Lock everything that decides the status, in the same order as a validation job."""
        # A job for another document may be replacing findings of this invoice.
        lock_comparisons(self._session)
        _, document = SearchService(self._session).get_invoice(invoice_id)
        self._session.refresh(document, with_for_update=True)
        validation = self._session.get(InvoiceValidation, invoice_id, populate_existing=True)
        if document.status not in _SETTLED or validation is None:
            raise DocumentBusyError
        return validation, document

    def _finish(self, document: Document, event_type: str, message: str) -> None:
        self._session.flush()
        refresh_status(self._session, document)
        self._session.add(
            ProcessingEvent(
                document_id=document.id,
                user_id=self._user_id,
                event_type=event_type,
                message=message,
                details={"status": document.status.value},
            )
        )
        self._session.commit()

    def _read(self, invoice_id: uuid.UUID) -> InvoiceValidation:
        self._session.expire_all()
        return self._session.get_one(InvoiceValidation, invoice_id)
