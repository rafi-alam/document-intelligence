"""Runs every check that needs only the invoice itself."""

from dataclasses import dataclass
from datetime import date

from app.validation.fields import check_currency, check_plausibility, check_presence
from app.validation.sums import SUM_CHECKS, CheckResult
from app.validation.types import Finding, InvoiceRecord, ValidationOptions


@dataclass(frozen=True)
class ValidationReport:
    findings: list[Finding]
    # For each sum check: passed, failed or not_checked.
    checks: dict[str, CheckResult]


def validate(invoice: InvoiceRecord, options: ValidationOptions, today: date) -> ValidationReport:
    findings = [
        *check_presence(invoice, options.required_fields),
        *check_plausibility(invoice, today),
        *check_currency(invoice),
    ]
    checks = {}
    for name, check in SUM_CHECKS.items():
        checks[name], found = check(invoice, options)
        findings.extend(found)
    return ValidationReport(findings, checks)
