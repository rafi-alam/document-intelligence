"""Writes the results as tables for people, and as JSON for programs."""

import dataclasses
import json
import os
import platform
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from statistics import median
from typing import Any

from app.extraction.prompts import PROMPT_VERSION
from app.extraction.types import HEADER_FIELDS, LINE_FIELDS
from evaluation.models import StandIn
from evaluation.scoring import FieldScore, InvoiceScore, Outcome, Score

_GROUPS = {"digital": "PDF with text", "scan": "Scans and photos", "spreadsheet": "Spreadsheets"}
_STAND_IN_NOTE = """\
> **This is not the accuracy of AI extraction.** A stand-in answered from the labels, as a language
> model without mistakes would. The numbers show how well everything around the model works: OCR,
> reading of numbers and dates, checks and comparisons.
"""


def write_results(folder: Path, result: Score, model: str, date: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    details = {
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "date": date,
        "machine": _machine(),
        "documents": [
            {
                **{k: v for k, v in dataclasses.asdict(d).items() if k != "invoices"},
                "group": result.groups[d.file],
                "expected_error": result.expected_errors[d.file],
            }
            for d in result.documents
        ],
        "invoices": [dataclasses.asdict(invoice) for invoice in result.invoices],
        "field_count": len(result.fields),
        "line_item_field_count": len(result.item_fields),
        # Only the fields that are not correct. The others equal the labels.
        "mistakes": [
            dataclasses.asdict(cell)
            for cell in (*result.fields, *result.item_fields)
            if cell.outcome != Outcome.CORRECT
        ],
        "invented_invoices": result.invented,
        "invented_line_items": result.invented_items,
        "pairs": {
            "missed": [pair.model_dump() for pair in result.pairs_missed],
            "false": [dataclasses.asdict(pair) for pair in result.pairs_false],
        },
    }
    text = json.dumps(details, indent=1, ensure_ascii=False, default=sorted)
    (folder / "results.json").write_text(text + "\n", encoding="utf-8")
    report = folder / "report.md"
    report.write_text(render(result, model, date), encoding="utf-8")
    return report


def render(result: Score, model: str, date: str) -> str:
    sections = [
        f"# Evaluation with {model}\n",
        _STAND_IN_NOTE if model == StandIn.model else "",
        f"Measured on {date}, prompt version {PROMPT_VERSION}. {_machine()}\n",
        _documents(result),
        _fields(result),
        _invoices(result),
        _validation(result),
        _pairs(result),
        _times(result),
        _mistakes(result),
    ]
    return "\n".join(section for section in sections if section)


def _machine() -> str:
    return f"{platform.system()} with {os.cpu_count()} processor cores, Python " + (
        platform.python_version()
    )


def share(part: int, whole: int) -> str:
    return f"{part / whole:.1%} ({part} of {whole})" if whole else "-"


def _table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    # A "|" inside a value would start a new column.
    cells = (" | ".join(str(cell).replace("|", "\\|") for cell in line) for line in lines)
    return "\n".join(f"| {line} |" for line in cells) + "\n"


def _by_group[Item](
    items: Sequence[Item], group: Callable[[Item], str], count: Callable[[Sequence[Item]], object]
) -> list[object]:
    """One cell for each kind of file, then one for all."""
    parts = [[item for item in items if group(item) == name] for name in _GROUPS]
    return [*(count(part) for part in parts), count(items)]


def _documents(result: Score) -> str:
    readable = [d for d in result.documents if result.expected_errors[d.file] is None]
    broken = [d for d in result.documents if result.expected_errors[d.file] is not None]

    def row(name: str, *statuses: str) -> list[object]:
        def count(documents):
            return share(sum(d.status in statuses for d in documents), len(documents))

        return [name, *_by_group(readable, lambda d: result.groups[d.file], count)]

    refused = sum(d.error == result.expected_errors[d.file] for d in broken)
    return (
        "## Documents\n\n"
        + _table(
            ["", *_GROUPS.values(), "All"],
            [
                row("Success rate: processed to the end", "completed", "needs_review"),
                row("Failure rate", "failed", "rejected"),
                row("Of these, sent to a person", "needs_review"),
            ],
        )
        + f"\nBroken files refused with the right reason: {share(refused, len(broken))}.\n"
    )


def _correct(cells: Sequence[FieldScore]) -> str:
    return share(sum(c.outcome == Outcome.CORRECT for c in cells), len(cells))


def _fields(result: Score) -> str:
    def rows(cells: Sequence[FieldScore], names: Iterable[str]) -> list[list[object]]:
        lines = [
            [
                name.replace("_", " "),
                *_by_group([c for c in cells if c.field == name], lambda c: c.group, _correct),
            ]
            for name in names
        ]
        return [*lines, ["**All**", *_by_group(cells, lambda c: c.group, _correct)]]

    header = ["Field", *_GROUPS.values(), "All"]
    cells = [*result.fields, *result.item_fields]
    bad = [c for c in cells if c.outcome != Outcome.CORRECT]
    wrong = [c for c in bad if c.outcome == Outcome.WRONG]
    return (
        "## Accuracy of the fields\n\nA field counts as correct when the value is right, or when "
        "the document does not show it and the system says so.\n\n"
        + _table(header, rows(result.fields, HEADER_FIELDS))
        + "\nLine items:\n\n"
        + _table(header, rows(result.item_fields, LINE_FIELDS))
        + f"\nOf the {len(bad)} fields that are not correct, {len(bad) - len(wrong)} are empty and "
        f"{len(wrong)} hold a wrong value. The system itself marked "
        f"{sum(c.is_flagged for c in bad)} of the {len(bad)} as uncertain.\n"
        f"Line items that are not in the document: {result.invented_items.total()}.\n"
    )


def _invoices(result: Score) -> str:
    def row(name: str, test: Callable[[InvoiceScore], bool], items=result.invoices):
        def count(invoices):
            return share(sum(map(test, invoices)), len(invoices))

        return [name, *_by_group(items, lambda i: i.group, count)]

    with_items = [i for i in result.invoices if i.items_correct is not None]
    unnoticed = [
        i for i in result.invoices if i.is_valid and not (i.header_correct and _items_fine(i))
    ]
    return (
        "## Accuracy of whole invoices\n\n"
        + _table(
            ["", *_GROUPS.values(), "All"],
            [
                row("Found", lambda i: i.is_found),
                row("All 8 header fields correct", lambda i: i.header_correct),
                row(
                    "Header and every line item correct",
                    lambda i: i.header_correct and bool(i.items_correct),
                    with_items,
                ),
            ],
        )
        + f"\nInvoices reported that are not there: {result.invented.total()}.\n"
        f"Invoices with a mistake that the system called valid, so that nobody would look: "
        f"**{len(unnoticed)}**.\n"
    )


def _items_fine(invoice: InvoiceScore) -> bool:
    return invoice.items_correct is not False


def _validation(result: Score) -> str:
    rules = sorted(
        {rule for i in result.invoices for rule in (*i.expected_problems, *i.reported_problems)}
    )

    def counts(rule: str) -> tuple[int, int, int]:
        expected = [rule in i.expected_problems for i in result.invoices]
        reported = [rule in i.reported_problems for i in result.invoices]
        both = sum(e and r for e, r in zip(expected, reported, strict=True))
        return sum(expected), both, sum(reported) - both

    numbers = {rule: counts(rule) for rule in rules}
    expected, found, false = (sum(n[i] for n in numbers.values()) for i in range(3))
    agree = sum(i.expected_problems == i.reported_problems for i in result.invoices)
    return (
        "## Validation\n\nProblems that were planted in the documents, and those that the system "
        "reported. Doubts about reading (`unconfirmed_field`) are not counted here.\n\n"
        + _table(
            ["Problem", "Planted", "Found", "False alarms"],
            [
                *([f"`{rule}`", *numbers[rule]] for rule in rules),
                ["**All**", expected, found, false],
            ],
        )
        + f"\n- Planted problems that were found: {share(found, expected)}\n"
        f"- Reported problems that are real: {share(found, found + false)}\n"
        f"- Invoices with exactly the right result: {share(agree, len(result.invoices))}\n"
    )


def _pairs(result: Score) -> str:
    return (
        "## Comparing documents\n\n"
        f"- Pairs found, with the right differences: "
        f"{share(len(result.pairs_found), len(result.pairs_expected))}\n"
        f"- Pairs reported that are not in the labels, or with other differences: "
        f"{len(result.pairs_false)}\n"
    )


def _times(result: Score) -> str:
    rows = []
    for group, title in _GROUPS.items():
        documents = [
            d
            for d in result.documents
            if result.groups[d.file] == group and d.status in ("completed", "needs_review")
        ]
        if documents:
            columns = (
                [d.read_seconds for d in documents],
                [d.model_seconds for d in documents],
                [d.other_seconds for d in documents],
                [d.seconds for d in documents],
            )
            medians = [f"{median(column):.1f}" for column in columns]
            rows.append([title, len(documents), *medians, f"{max(columns[3]):.1f}"])
    pages = sum(d.page_count or 0 for d in result.documents)
    return (
        "## Processing time\n\nSeconds for one document (median), one at a time and without "
        "waiting in the queue.\n\n"
        + _table(
            ["", "Documents", "Reading the text", "Language model", "Everything else", "All",
             "Slowest"],
            rows,
        )
        + f"\nAll documents together have {pages} pages.\n"
    )  # fmt: skip


def _mistakes(result: Score) -> str:
    """Every difference, so that nobody has to trust the totals."""
    rows: list[list[Any]] = []
    for cell in (*result.fields, *result.item_fields):
        if cell.outcome != Outcome.CORRECT:
            line = f", line {cell.line_item}" if cell.line_item else ""
            rows.append(
                [
                    f"{cell.file} no. {cell.invoice}{line}",
                    cell.field.replace("_", " "),
                    cell.expected or "(not shown)",
                    cell.actual or "(empty)",
                    "yes" if cell.is_flagged else "no",
                ]
            )
    problems = [
        [
            f"{i.file} no. {i.position}",
            ", ".join(sorted(i.expected_problems - i.reported_problems)) or "-",
            ", ".join(sorted(i.reported_problems - i.expected_problems)) or "-",
        ]
        for i in result.invoices
        if i.expected_problems != i.reported_problems
    ]
    failed = [
        [d.file, d.status, d.error or "-", result.expected_errors[d.file] or "-"]
        for d in result.documents
        if d.error != result.expected_errors[d.file]
    ]
    text = "## Every mistake\n\n"
    if rows:
        text += _table(["Where", "Field", "Right", "System", "Marked uncertain"], rows) + "\n"
    if problems:
        text += _table(["Invoice", "Problem not found", "False alarm"], problems) + "\n"
    if failed:
        text += _table(["Document", "Status", "Error", "Expected error"], failed) + "\n"
    return text if rows or problems or failed else text + "None.\n"
