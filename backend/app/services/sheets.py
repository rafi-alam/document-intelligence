"""Says which rows of a spreadsheet belong to which invoice, and which cells need a check."""

import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONPATH
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Document,
    DocumentPage,
    Extraction,
    Invoice,
    InvoiceValidation,
    LineItem,
    ValidationFinding,
)
from app.models.enums import DocumentStatus, Severity, ValidationStatus
from app.services.errors import DocumentNotFoundError
from app.services.validation import is_accepted

_SETTLED = (DocumentStatus.COMPLETED, DocumentStatus.NEEDS_REVIEW)
_ON_PAGE = cast("$.*.source.page_number ? (@ == $page)", JSONPATH)


@dataclass(frozen=True)
class InvoiceRows:
    position: int
    # None while the document is processed or the checks have not run.
    validation_status: ValidationStatus | None
    rows: list[int]
    # Cells with a finding that nobody accepted, such as {"H2": Severity.ERROR}.
    open_cells: dict[str, Severity]


@dataclass(frozen=True)
class SheetPage:
    """What is known about one block of rows. Empty for a page that is no table."""

    title_row: int | None = None
    # By column: {"A": "Invoice number", "B": "Date"}.
    titles: dict[str, str] = field(default_factory=dict)
    invoices: list[InvoiceRows] = field(default_factory=list)


class SheetService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def describe(self, document_id: uuid.UUID, page_number: int) -> SheetPage:
        document = self._session.get(Document, document_id)
        if document is None:
            raise DocumentNotFoundError
        page = self._session.scalar(
            select(DocumentPage).where(
                DocumentPage.document_id == document_id, DocumentPage.page_number == page_number
            )
        )
        if page is None or page.table_rows is None:
            return SheetPage()
        invoices = self._invoices_on(document_id, page_number)
        title_row, titles = self._titles(page, invoices)
        is_settled = document.status in _SETTLED
        open_findings = self._open_findings(invoices) if is_settled else {}
        return SheetPage(
            title_row,
            titles,
            [
                InvoiceRows(
                    position=invoice.position,
                    validation_status=(
                        invoice.validation.status if is_settled and invoice.validation else None
                    ),
                    rows=sorted(_rows_of(invoice, page_number)),
                    open_cells=_cells_of(invoice, open_findings.get(invoice.id, []), page_number),
                )
                for invoice in invoices
            ],
        )

    def _invoices_on(self, document_id: uuid.UUID, page_number: int) -> list[Invoice]:
        variables = func.jsonb_build_object("page", page_number)
        return list(
            self._session.scalars(
                select(Invoice)
                .join(Extraction, Extraction.id == Invoice.extraction_id)
                .where(
                    Extraction.document_id == document_id,
                    Extraction.is_current,
                    or_(
                        func.jsonb_path_exists(Invoice.field_details, _ON_PAGE, variables),
                        Invoice.line_items.any(
                            func.jsonb_path_exists(LineItem.field_details, _ON_PAGE, variables)
                        ),
                    ),
                )
                .options(selectinload(Invoice.line_items), selectinload(Invoice.validation))
                .order_by(Invoice.position)
            )
        )

    def _open_findings(self, invoices: list[Invoice]) -> dict[uuid.UUID, list[ValidationFinding]]:
        found: dict[uuid.UUID, list[ValidationFinding]] = defaultdict(list)
        for finding in self._session.scalars(
            select(ValidationFinding)
            .join(InvoiceValidation, InvoiceValidation.invoice_id == ValidationFinding.invoice_id)
            .where(
                ValidationFinding.invoice_id.in_([invoice.id for invoice in invoices]),
                ValidationFinding.requires_review,
                ~is_accepted(),
            )
        ):
            found[finding.invoice_id].append(finding)
        return found

    def _titles(
        self, page: DocumentPage, invoices: list[Invoice]
    ) -> tuple[int | None, dict[str, str]]:
        """The row above the first invoice of the sheet, which may be on an earlier page."""
        first = self._session.scalars(
            select(DocumentPage)
            .where(
                DocumentPage.document_id == page.document_id,
                DocumentPage.sheet_name.is_not_distinct_from(page.sheet_name),
                DocumentPage.table_rows.is_not(None),
            )
            .order_by(DocumentPage.page_number)
            .limit(1)
        ).one()
        if first.page_number != page.page_number:
            invoices = self._invoices_on(first.document_id, first.page_number)
        used = [row for invoice in invoices for row in _rows_of(invoice, first.page_number)]
        if not used:
            return None, {}
        above = [row for row in first.table_rows or [] if row["row"] < min(used)]
        if not above:
            return None, {}
        return above[-1]["row"], {
            column: str(title) for column, title in above[-1]["cells"].items() if title is not None
        }


def _rows_of(invoice: Invoice, page_number: int) -> set[int]:
    rows = set()
    for details in (invoice.field_details, *(item.field_details for item in invoice.line_items)):
        for name in details:
            # The currency can come from a column title, which belongs to no invoice.
            cell = None if name == "currency" else _cell(details, name, page_number)
            if cell:
                rows.add(int(re.sub(r"\D", "", cell)))
    return rows


def _cells_of(
    invoice: Invoice, findings: list[ValidationFinding], page_number: int
) -> dict[str, Severity]:
    items = {item.position: item for item in invoice.line_items}
    cells: dict[str, Severity] = {}
    for finding in findings:
        row = invoice if finding.line_item is None else items.get(finding.line_item)
        cell = _cell(row.field_details, finding.field, page_number) if row else None
        if cell and cells.get(cell) != Severity.ERROR:
            cells[cell] = finding.severity
    return cells


def _cell(details: dict[str, Any], name: str | None, page_number: int) -> str | None:
    source = (details.get(name or "") or {}).get("source")
    return source["cell"] if source and source["page_number"] == page_number else None
