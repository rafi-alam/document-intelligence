from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.corrections import CorrectionIn
from app.services.corrections import Change


def test_only_given_fields_change():
    body = CorrectionIn.model_validate(
        {
            "fields": {"total": "1437.50", "invoice_date": "2026-11-03", "customer_name": None},
            "line_items": [{"position": 2, "quantity": 3}],
        }
    )
    assert body.changes() == [
        Change("invoice_date", date(2026, 11, 3)),
        Change("customer_name", None),
        Change("total", Decimal("1437.50")),
        Change("quantity", Decimal(3), line_item=2),
    ]


def test_text_is_tidied():
    fields = {"currency": " usd ", "supplier_name": " Acme\x00 Ltd "}
    changes = CorrectionIn.model_validate({"fields": fields}).changes()
    assert {change.field: change.value for change in changes} == {
        "currency": "USD",
        "supplier_name": "Acme Ltd",
    }


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"fields": {}},
        {"line_items": [{"position": 1}]},
        {"fields": {"total": "about 5"}},
        {"fields": {"total": "NaN"}},
        {"fields": {"total": "1e400"}},
        {"fields": {"invoice_date": "03/11/2026"}},
        {"fields": {"currency": "XYZ"}},
        {"fields": {"supplier_name": "  "}},
        {"fields": {"totl": "5"}},
        {"line_items": [{"position": 1, "tax": "5"}, {"position": 1, "tax": "6"}]},
    ],
)
def test_bad_requests_are_refused(body):
    with pytest.raises(ValidationError):
        CorrectionIn.model_validate(body)
