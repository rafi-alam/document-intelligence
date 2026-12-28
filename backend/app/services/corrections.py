"""Saves what a person corrects, next to the extracted values and never over them."""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.extraction.types import FieldValue
from app.models import Correction, Document, Invoice, LineItem, ProcessingEvent
from app.models.enums import FieldState
from app.services.documents import DocumentService
from app.services.errors import (
    InvoiceNotFoundError,
    LineItemNotFoundError,
    NothingToCorrectError,
)
from app.services.search import SearchService
from app.validation.types import display


@dataclass(frozen=True)
class Change:
    field: str
    # None says that the document does not show the value.
    value: FieldValue
    # Position of the line item, or None for a field of the invoice itself.
    line_item: int | None = None


class CorrectionService:
    def __init__(self, session: Session, documents: DocumentService, user_id: uuid.UUID) -> None:
        self._session = session
        self._documents = documents
        self._user_id = user_id

    def correct(
        self, invoice_id: uuid.UUID, changes: Iterable[Change], reason: str | None
    ) -> tuple[Invoice, Document]:
        """Save the changes together and check the invoice again in the background.

        Giving the value that is already there confirms it, if the system was unsure of it.
        """
        search = SearchService(self._session)
        _, document = search.get_invoice(invoice_id)
        # From here on no other correction or job can start on this document.
        self._session.get(Document, document.id, with_for_update=True)
        invoice, document = search.get_invoice(invoice_id)

        items = {item.position: item for item in invoice.line_items}
        labels = []
        for change in changes:
            item = None
            if change.line_item is not None:
                item = items.get(change.line_item)
                if item is None:
                    raise LineItemNotFoundError(change.line_item)
            if self._apply(invoice, item, change, reason):
                label = change.field.replace("_", " ")
                labels.append(f"{label} of line item {item.position}" if item else label)
        if not labels:
            raise NothingToCorrectError
        self._session.add(
            ProcessingEvent(
                document_id=document.id,
                user_id=self._user_id,
                event_type="invoice_corrected",
                message=f"Invoice {invoice.position} was corrected: {', '.join(labels)}.",
                details={"invoice_id": str(invoice.id), "invoice_position": invoice.position},
            )
        )
        # Refuses while the document is being processed. It also commits everything above.
        self._documents.validate_invoices(document.id)
        return search.get_invoice(invoice_id)

    def history(self, invoice_id: uuid.UUID) -> Sequence[tuple[Correction, int | None]]:
        """Newest first, each with the position of its line item.

        Also for an invoice that a later extraction replaced.
        """
        if self._session.get(Invoice, invoice_id) is None:
            raise InvoiceNotFoundError
        rows = self._session.execute(
            select(Correction, LineItem.position)
            .outerjoin(LineItem, LineItem.id == Correction.line_item_id)
            .where(Correction.invoice_id == invoice_id)
            .order_by(Correction.created_at.desc())
        )
        return [(correction, position) for correction, position in rows]

    def document_history(
        self, document_id: uuid.UUID, page: int, page_size: int
    ) -> tuple[list[tuple[Correction, int | None, int]], int]:
        """Newest first, each with the positions of its line item and of its invoice."""
        self._documents.get(document_id)
        query = (
            select(Correction, LineItem.position, Invoice.position)
            .join(Invoice, Invoice.id == Correction.invoice_id)
            .outerjoin(LineItem, LineItem.id == Correction.line_item_id)
            .where(Invoice.document_id == document_id)
        )
        total = self._session.scalar(
            query.with_only_columns(func.count(), maintain_column_froms=True)
        )
        rows = self._session.execute(
            query.order_by(Correction.created_at.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return [(correction, item, invoice) for correction, item, invoice in rows], total or 0

    def _apply(
        self, invoice: Invoice, item: LineItem | None, change: Change, reason: str | None
    ) -> bool:
        """False when there is nothing to change or confirm."""
        in_force = invoice.correction_of(change.field, item)
        previous = invoice.current_value(change.field, item)
        if previous == change.value:
            state = (item or invoice).field_details[change.field]["state"]
            is_settled = state in (FieldState.FOUND, FieldState.MISSING)
            if in_force or is_settled:
                return False
        if in_force:
            self._session.execute(
                update(Correction).where(Correction.id == in_force.id).values(is_current=False)
            )
        self._session.add(
            Correction(
                invoice_id=invoice.id,
                line_item_id=item.id if item else None,
                field=change.field,
                previous_value=display(previous),
                corrected_value=display(change.value),
                reason=reason,
                user_id=self._user_id,
            )
        )
        self._session.flush()
        return True
