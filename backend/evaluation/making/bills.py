"""Describes an invoice: what is printed on it, and what the right answers are."""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

HEADER = (
    "invoice_number", "invoice_date", "supplier_name", "customer_name", "currency", "subtotal",
    "tax", "total",
)  # fmt: skip
NOT_SHOWN: dict[str, str | None] = {"value": None, "text": None}


def _grouped(digits: str, mark: str, south_asian: bool = False) -> str:
    head, tail = digits[:-3], digits[-3:]
    size = 2 if south_asian else 3
    groups = []
    while head:
        groups.insert(0, head[-size:])
        head = head[:-size]
    return mark.join([*groups, tail])


def write_amount(amount: Decimal, style: str) -> str:
    """us 1,234.50 - eu 1.234,50 - swiss 1'234.50 - south_asian 1,23,456.00 - whole 1,234"""
    whole, _, decimals = f"{abs(amount):.2f}".partition(".")
    group, point = {"eu": (".", ","), "swiss": ("'", ".")}.get(style, (",", "."))
    text = _grouped(whole, group, style == "south_asian")
    if style != "whole":
        text += point + decimals
    return f"-{text}" if amount < 0 else text


@dataclass(frozen=True)
class Item:
    description: str
    quantity: str
    unit_price: str
    tax: str | None = None
    # Set only to print a wrong amount.
    printed_total: str | None = None

    @property
    def total(self) -> Decimal:
        return Decimal(self.printed_total or Decimal(self.quantity) * Decimal(self.unit_price))


@dataclass(frozen=True)
class Bill:
    supplier: str
    address: tuple[str, ...]
    items: tuple[Item, ...]
    number: str | None
    issued: date | None
    # The date as printed.
    date_text: str | None
    currency: str | None
    customer: str | None = None
    customer_address: tuple[str, ...] = ()
    # How the currency is printed: as a line "Currency: USD", or against each amount.
    currency_line: str | None = None
    currency_mark: str = ""
    style: str = "us"
    tax_rate: str | None = None
    tax_label: str = "VAT"
    shows_subtotal: bool = True
    # Lines between the subtotal and the tax, such as a discount.
    adjustments: tuple[tuple[str, str], ...] = ()
    # Other numbers and dates, which must not be taken for the invoice's own.
    details: tuple[tuple[str, str], ...] = ()
    after_total: tuple[tuple[str, str], ...] = ()
    notes: tuple[str, ...] = ()
    words: dict[str, str] = field(default_factory=dict)
    # Amounts to print although they are wrong.
    printed: dict[str, str] = field(default_factory=dict)
    # The date or the currency can be read in more than one way.
    unclear: tuple[str, ...] = ()
    problems: tuple[str, ...] = ()

    @property
    def subtotal(self) -> Decimal:
        return Decimal(self.printed.get("subtotal") or sum(item.total for item in self.items))

    @property
    def tax(self) -> Decimal | None:
        if "tax" in self.printed:
            return Decimal(self.printed["tax"])
        if any(item.tax for item in self.items):
            return sum((Decimal(item.tax or 0) for item in self.items), Decimal(0))
        if self.tax_rate is None:
            return None
        taxed = self.subtotal + sum(Decimal(amount) for _, amount in self.adjustments)
        unit = Decimal(1) if self.style == "whole" else Decimal("0.01")
        return (taxed * Decimal(self.tax_rate) / 100).quantize(unit, ROUND_HALF_UP)

    @property
    def total(self) -> Decimal:
        adjusted = self.subtotal + sum(Decimal(amount) for _, amount in self.adjustments)
        return Decimal(self.printed.get("total") or adjusted + (self.tax or 0))

    def money(self, amount: Decimal) -> str:
        text = write_amount(amount, self.style)
        if self.currency_mark and amount < 0:
            return f"-{self.currency_mark}{text[1:]}"
        return self.currency_mark + text

    def word(self, name: str, default: str) -> str:
        return self.words.get(name, default)

    def label(self, with_items: bool = True) -> dict[str, Any]:
        """The right answers."""
        fields = dict.fromkeys(HEADER, NOT_SHOWN)
        currency_text = self.currency_line or self.currency_mark.strip() or None
        fields |= {
            "invoice_number": {"value": self.number, "text": self.number},
            "invoice_date": {
                "value": self.issued.isoformat() if self.issued else None,
                "text": self.date_text,
            },
            "supplier_name": {"value": self.supplier, "text": self.supplier},
            "customer_name": {"value": self.customer, "text": self.customer},
            "currency": {"value": self.currency, "text": currency_text},
            "total": self._amount(self.total),
        }
        if self.shows_subtotal:
            fields["subtotal"] = self._amount(self.subtotal)
        if self.tax is not None:
            fields["tax"] = self._amount(self.tax)
        for name in self.unclear:
            fields[name] = {"value": None, "text": fields[name]["text"]}
        items = [
            {
                "description": {"value": item.description, "text": item.description},
                "quantity": {"value": item.quantity, "text": item.quantity},
                "unit_price": self._amount(Decimal(item.unit_price)),
                "tax": self._amount(Decimal(item.tax)) if item.tax else NOT_SHOWN,
                "line_total": self._amount(item.total),
            }
            for item in self.items
        ]
        return {
            "fields": fields,
            "line_items": items if with_items else None,
            "problems": list(self.problems),
        }

    def _amount(self, amount: Decimal) -> dict[str, str | None]:
        unit = Decimal(1) if self.style == "whole" else Decimal("0.01")
        return {"value": str(amount.quantize(unit)), "text": self.money(amount)}
