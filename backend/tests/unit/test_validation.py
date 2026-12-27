from datetime import date
from decimal import Decimal

import pytest

from app.models.enums import FieldState, Severity
from app.validation.engine import validate
from app.validation.money import tolerance_for
from app.validation.types import FieldRecord
from tests.invoice_records import VALIDATION_OPTIONS, field, line, record

TODAY = date(2026, 12, 27)


def run(invoice):
    return validate(invoice, VALIDATION_OPTIONS, TODAY)


def problems(invoice):
    """Rule, field and severity of everything that was found."""
    return [(f.rule.value, f.field, f.severity.value) for f in run(invoice).findings]


def test_correct_invoice_has_no_findings():
    items = [
        line(description="Beans", quantity=10, unit_price="100.00", line_total="1000.00"),
        line(description="Cups", quantity=5, unit_price="50.00", line_total="250.00"),
    ]
    report = run(record(*items))
    assert report.findings == []
    assert report.checks == {
        "line_totals": "passed",
        "subtotal": "passed",
        "tax": "not_checked",
        "total": "passed",
    }


@pytest.mark.parametrize(
    "name", ["invoice_number", "invoice_date", "supplier_name", "currency", "total"]
)
def test_missing_mandatory_field(name):
    assert problems(record(**{name: None})) == [("missing_field", name, "error")]


def test_fields_that_may_be_missing():
    report = run(record(customer_name=None, subtotal=None, tax=None))
    assert report.findings == []
    assert report.checks["total"] == "not_checked"


def test_uncertain_field_is_not_reported_as_missing():
    unreadable = FieldRecord(None, FieldState.UNREADABLE, "#REF!", "cell_error")
    [finding] = run(record(total=unreadable)).findings
    assert (finding.rule, finding.severity) == ("unconfirmed_field", Severity.WARNING)
    assert finding.actual == "#REF!"


def test_uncertain_line_items_give_one_finding():
    doubtful = FieldRecord(None, FieldState.UNCERTAIN, "1O", "page_hard_to_read")
    invoice = record(*[line(description="A", quantity=doubtful, tax=doubtful)] * 30)
    [finding] = run(invoice).findings
    assert finding.field == "line_items"
    assert finding.description.startswith("60 value(s)")


def test_wrong_total():
    [finding] = run(record(total="1473.50")).findings
    assert finding.rule == "total_mismatch"
    assert (finding.expected, finding.actual) == ("1437.50", "1473.50")
    assert finding.requires_review
    assert len(finding.sources) == 3


@pytest.mark.parametrize(("total", "is_wrong"), [("1437.51", False), ("1437.52", True)])
def test_rounding_is_tolerated(total, is_wrong):
    assert bool(run(record(total=total)).findings) == is_wrong


def test_tolerance_depends_on_the_currency():
    assert [tolerance_for(code, Decimal("0.01")) for code in ("USD", "JPY", "KWD", None)] == [
        Decimal("0.01"),
        Decimal("1"),
        Decimal("0.001"),
        Decimal("0.01"),
    ]


def test_total_that_already_includes_the_tax_is_only_questioned():
    assert problems(record(total="1250.00")) == [("total_mismatch", "total", "warning")]


def test_difference_without_a_tax():
    assert problems(record(tax=None)) == [("total_mismatch", "total", "warning")]
    assert problems(record(tax=None, total="1250.00")) == []


def test_line_total_mismatch():
    items = [
        line(quantity=10, unit_price="100.00", line_total="1000.00"),
        line(quantity=5, unit_price="50.00", line_total="520.00"),
    ]
    findings = run(record(*items)).findings
    assert [f.rule.value for f in findings] == ["line_total_mismatch", "subtotal_mismatch"]
    assert (findings[0].line_item, findings[0].expected) == (2, "250.00")
    assert (findings[1].expected, findings[1].actual) == ("1520.00", "1250.00")


def test_rounded_unit_price_is_explained_and_needs_no_review():
    item = line(quantity=1000, unit_price="0.33", line_total="333.33")
    report = run(record(item, subtotal="333.33", tax=0, total="333.33"))
    [finding] = report.findings
    assert (finding.severity, finding.requires_review) == (Severity.INFO, False)
    assert report.checks["line_totals"] == "passed"


def test_line_totals_with_tax():
    items = [
        line(quantity=1, unit_price="1000.00", tax="150.00", line_total="1150.00"),
        line(quantity=1, unit_price="250.00", tax="37.50", line_total="287.50"),
    ]
    report = run(record(*items))
    assert report.findings == []
    assert set(report.checks.values()) == {"passed"}


def test_line_items_are_compared_with_the_total_without_a_subtotal():
    items = [line(line_total="1000.00"), line(line_total="250.00")]
    assert problems(record(*items, subtotal=None)) == []
    assert problems(record(*items, subtotal=None, total="1500.00")) == [
        ("subtotal_mismatch", "total", "error")
    ]


def test_incomplete_line_items_prove_nothing():
    report = run(record(line(line_total="1000.00"), line(description="Cups")))
    assert report.findings == []
    assert report.checks["subtotal"] == "not_checked"


def test_many_rounded_lines_may_drift():
    items = [line(line_total="0.33")] * 100
    assert problems(record(*items, subtotal="33.33", tax=0, total="33.33")) == []


def test_tax_of_line_items():
    items = [line(tax="100.00", line_total="1250.00")]
    findings = [f for f in run(record(*items)).findings if f.field == "tax"]
    assert [(f.rule, f.expected, f.actual) for f in findings] == [
        ("tax_mismatch", "100.00", "187.50")
    ]


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("VAT 15%\t187.50", []),
        ("VAT (15.0 %)\t187.50", []),
        ("VAT 20%\t187.50", [("tax_mismatch", "tax", "warning")]),
        # Two rates in one line: it is not clear which one applies.
        ("5% and 20%\t187.50", []),
        ("Tax\t187.50", []),
    ],
)
def test_printed_tax_rate(quote, expected):
    assert problems(record(tax=field("187.50", "money", quote=quote))) == expected


def test_rate_of_a_tax_that_is_included():
    tax = field("130.43", "money", quote="Includes VAT 15%\t130.43")
    assert problems(record(subtotal=None, tax=tax, total="1000.00")) == []


def test_unusual_tax_rate():
    assert problems(record(tax="900.00", total="2150.00")) == [
        ("tax_rate_unusual", "tax", "warning")
    ]


def test_signs():
    credit_note = record(subtotal="-1250.00", tax="-187.50", total="-1437.50")
    assert problems(credit_note) == []
    assert ("mixed_signs", "total", "error") in problems(record(total="-1437.50"))


def test_zero_total_and_future_date():
    assert problems(record(subtotal=0, tax=0, total=0)) == [("zero_total", "total", "warning")]
    assert problems(record(invoice_date="2027-11-03")) == [
        ("future_date", "invoice_date", "warning")
    ]
    assert problems(record(invoice_date="2026-12-28")) == []


def printed(value, text):
    return FieldRecord(Decimal(value), FieldState.FOUND, text)


def test_currency_mismatch():
    assert problems(record(total=printed("1437.50", "€1,437.50"))) == [
        ("currency_mismatch", "currency", "error")
    ]
    # Many currencies are written as "$", so it proves nothing.
    assert problems(record(total=printed("1437.50", "$1,437.50"))) == []
    several = FieldRecord(None, FieldState.UNCERTAIN, "USD / EUR", "several_currencies")
    assert problems(record(currency=several)) == [("currency_mismatch", "currency", "error")]
