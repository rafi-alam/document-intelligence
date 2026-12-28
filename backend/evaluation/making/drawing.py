"""Draws invoices in three layouts, as PDF pages."""

import textwrap
from decimal import Decimal
from pathlib import Path

import pymupdf

from evaluation.making.bills import Bill

_LEFT, _RIGHT, _BOTTOM = 50, 545, 770
_BLACK, _GRAY = (0, 0, 0), (0.35, 0.35, 0.35)
_FONTS = {"sans": ("helv", "hebo"), "serif": ("tiro", "tibo"), "mono": ("cour", "cobo")}


class _Page:
    def __init__(self, document: pymupdf.Document, face: str = "sans", height: int = 842) -> None:
        self.page = document.new_page(width=595, height=height)
        self._fonts = [pymupdf.Font(name) for name in _FONTS[face]]

    def text(
        self,
        x: float,
        y: float,
        text: str,
        size: float = 10,
        bold: bool = False,
        right: bool = False,
        color: tuple[float, float, float] = _BLACK,
    ) -> None:
        font = self._fonts[bold]
        if right:
            x -= font.text_length(text, size)
        writer = pymupdf.TextWriter(self.page.rect)
        writer.append((x, y), text, font=font, fontsize=size)
        writer.write_text(self.page, color=color)

    def rule(self, y: float, left: float = _LEFT, right: float = _RIGHT) -> None:
        self.page.draw_line((left, y), (right, y), color=_GRAY, width=0.6)

    def band(self, y: float, height: float) -> None:
        rectangle = pymupdf.Rect(_LEFT, y, _RIGHT, y + height)
        self.page.draw_rect(rectangle, color=None, fill=(0.9, 0.92, 0.95))


def draw(document: pymupdf.Document, bill: Bill, layout: str) -> None:
    {"classic": _classic, "bands": _bands, "receipt": _receipt}[layout](document, bill)


def _classic(document: pymupdf.Document, bill: Bill) -> None:
    """Supplier on the left, numbers and dates on the right."""
    page = _Page(document)
    page.text(_LEFT, 70, bill.supplier, 15, bold=True)
    for index, line in enumerate(bill.address):
        page.text(_LEFT, 86 + index * 13, line, 9, color=_GRAY)
    page.text(_RIGHT, 72, bill.word("title", "INVOICE"), 20, bold=True, right=True)
    y = 110
    for name, value in _facts(bill):
        page.text(380, y, name, 9, color=_GRAY)
        page.text(_RIGHT, y, value, 10, right=True)
        y += 15
    if bill.customer:
        page.text(_LEFT, 160, bill.word("customer", "Bill to"), 9, color=_GRAY)
        page.text(_LEFT, 175, bill.customer, 11, bold=True)
        for index, line in enumerate(bill.customer_address):
            page.text(_LEFT, 189 + index * 13, line, 9)
    page, y = _table(document, page, bill, max(y, 215) + 20, "sans")
    _sums(page, bill, y + 22)


def _bands(document: pymupdf.Document, bill: Bill) -> None:
    """Labels stand above their values, and the supplier is centered."""
    page = _Page(document, "serif")
    center = 297.5
    length = pymupdf.Font("tibo").text_length(bill.supplier, 18)
    page.text(center - length / 2, 66, bill.supplier, 18, bold=True)
    address = ", ".join(bill.address)
    page.text(center - pymupdf.Font("tiro").text_length(address, 9) / 2, 82, address, 9)
    page.text(_LEFT, 120, bill.word("title", "Tax Invoice"), 14, bold=True)
    page.band(134, 38)
    facts = _facts(bill)
    for index, (name, value) in enumerate(facts):
        x = _LEFT + 8 + index * (_RIGHT - _LEFT) / len(facts)
        page.text(x, 148, name, 8, color=_GRAY)
        page.text(x, 164, value, 11, bold=True)
    if bill.customer:
        page.text(_LEFT + 8, 194, bill.word("customer", "Customer"), 8, color=_GRAY)
        page.text(_LEFT + 8, 209, bill.customer, 11)
        for index, line in enumerate(bill.customer_address):
            page.text(_LEFT + 8, 222 + index * 12, line, 9)
    page, y = _table(document, page, bill, 262, "serif")
    _sums(page, bill, y + 22)


def _receipt(document: pymupdf.Document, bill: Bill) -> None:
    """A narrow till receipt in the middle of the page."""
    page = _Page(document, "mono")
    left, right = 170, 425
    y = 70.0
    for index, line in enumerate((bill.supplier, *bill.address)):
        page.text(left, y, line, 13 if index == 0 else 9, bold=index == 0)
        y += 15
    y += 8
    for name, value in _facts(bill):
        page.text(left, y, f"{name}: {value}", 10)
        y += 14
    page.rule(y, left, right)
    for item in bill.items:
        y += 16
        page.text(left, y, item.description, 10)
        y += 13
        page.text(left + 12, y, f"{item.quantity} x {bill.money(Decimal(item.unit_price))}", 10)
        page.text(right, y, bill.money(item.total), 10, right=True)
    y += 10
    page.rule(y, left, right)
    for name, value, is_total in _sum_rows(bill):
        y += 16
        page.text(left, y, name, 12 if is_total else 10, bold=is_total)
        page.text(right, y, value, 12 if is_total else 10, bold=is_total, right=True)
    for note in bill.notes:
        y += 18
        page.text(left, y, note, 9)


def _facts(bill: Bill) -> list[tuple[str, str]]:
    facts = []
    if bill.number:
        facts.append((bill.word("number", "Invoice number"), bill.number))
    if bill.date_text:
        facts.append((bill.word("date", "Invoice date"), bill.date_text))
    facts.extend(bill.details)
    if bill.currency_line:
        facts.append((bill.word("currency", "Currency"), bill.currency_line))
    return facts


def _table(
    document: pymupdf.Document, page: _Page, bill: Bill, y: float, face: str
) -> tuple[_Page, float]:
    """The line items, on as many pages as they need."""
    has_tax = any(item.tax for item in bill.items)

    def titles(y: float) -> float:
        page.text(_LEFT, y, bill.word("description", "Description"), 9, bold=True)
        page.text(335, y, bill.word("quantity", "Qty"), 9, bold=True, right=True)
        page.text(415, y, bill.word("unit_price", "Unit price"), 9, bold=True, right=True)
        if has_tax:
            page.text(480, y, bill.tax_label, 9, bold=True, right=True)
        page.text(_RIGHT, y, bill.word("line_total", "Amount"), 9, bold=True, right=True)
        page.rule(y + 5)
        return y + 20

    y = titles(y)
    carried = Decimal(0)
    for item in bill.items:
        lines = textwrap.wrap(item.description, 44)
        if y + 13 * len(lines) > _BOTTOM - 40:
            page.text(415, y + 4, "Carried forward", 9, right=True)
            page.text(_RIGHT, y + 4, bill.money(carried), 9, right=True)
            number = document.page_count
            page.text(_LEFT, 815, f"{bill.supplier} - page {number}", 8, color=_GRAY)
            page = _Page(document, face)
            page.text(_LEFT, 50, f"{bill.word('number', 'Invoice number')} {bill.number}", 9)
            page.text(415, 72, "Brought forward", 9, right=True)
            page.text(_RIGHT, 72, bill.money(carried), 9, right=True)
            y = titles(94)
        page.text(335, y, item.quantity, right=True)
        page.text(415, y, bill.money(Decimal(item.unit_price)), right=True)
        if item.tax:
            page.text(480, y, bill.money(Decimal(item.tax)), right=True)
        page.text(_RIGHT, y, bill.money(item.total), right=True)
        for line in lines:
            page.text(_LEFT, y, line)
            y += 13
        y += 5
        carried += item.total
    page.rule(y - 8)
    return page, y


def _sum_rows(bill: Bill) -> list[tuple[str, str, bool]]:
    """Label, amount, and whether this is the total."""
    rows = []
    if bill.shows_subtotal:
        rows.append((bill.word("subtotal", "Subtotal"), bill.money(bill.subtotal), False))
    for name, amount in bill.adjustments:
        rows.append((name, bill.money(Decimal(amount)), False))
    if bill.tax is not None:
        rate = f" {bill.tax_rate}%" if bill.tax_rate else ""
        rows.append((f"{bill.tax_label}{rate}", bill.money(bill.tax), False))
    rows.append((bill.word("total", "Total"), bill.money(bill.total), True))
    rows.extend((name, value, False) for name, value in bill.after_total)
    return rows


def _sums(page: _Page, bill: Bill, y: float) -> None:
    for name, value, is_total in _sum_rows(bill):
        size = 12 if is_total else 10
        page.text(350, y, name, size, bold=is_total)
        page.text(_RIGHT, y, value, size, bold=is_total, right=True)
        y += 17
    y += 18
    for note in bill.notes:
        for line in textwrap.wrap(note, 95):
            page.text(_LEFT, y, line, 9)
            y += 13


def save(document: pymupdf.Document, path: Path, **options: object) -> None:
    document.subset_fonts()
    # Fixed facts, so that the same description always gives the same file.
    document.set_metadata({"producer": "Document Intelligence evaluation dataset"})
    document.save(path, garbage=4, deflate=True, no_new_id=True, **options)
