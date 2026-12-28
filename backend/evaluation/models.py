"""The language models that the evaluation can use."""

import hashlib
import json
import re
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.extraction.llm import Completion, LlmClient
from app.extraction.types import HEADER_FIELDS, LINE_FIELDS, Prompt
from evaluation.labels import LabelledDocument, LabelledInvoice, Value


class RecordingClient:
    """Asks the real model and keeps every answer in a file.

    A run that stopped at a daily limit continues without asking again, and the results can be
    calculated again later without a key. Requests are spread out to stay under the limit for
    each minute; this waiting is not part of the measured time.
    """

    def __init__(
        self,
        client: LlmClient,
        file: Path,
        requests_per_minute: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = client.model
        self._client = client
        self._file = file
        self._pause = 60 / requests_per_minute
        self._clock = clock
        self._sleep = sleep
        self._last_request: float | None = None
        self._answers: dict[str, dict[str, Any]] = (
            json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        )
        # What the model needed for the answers given so far, also when they came from the file.
        self.answer_seconds = 0.0
        # Time spent in complete(), which is not time that the system itself needed.
        self.seconds_here = 0.0
        self.new_requests = 0

    def complete(self, prompt: Prompt, schema: dict[str, Any]) -> Completion:
        started = self._clock()
        try:
            key = _key(self.model, prompt)
            answer = self._answers.get(key) or self._ask(key, prompt, schema)
        finally:
            self.seconds_here += self._clock() - started
        self.answer_seconds += answer["seconds"]
        return Completion(answer["answer"], answer["input_tokens"], answer["output_tokens"])

    def _ask(self, key: str, prompt: Prompt, schema: dict[str, Any]) -> dict[str, Any]:
        if self._last_request is not None:
            self._sleep(max(0.0, self._last_request + self._pause - self._clock()))
        self._last_request = started = self._clock()
        self.new_requests += 1
        completion = self._client.complete(prompt, schema)
        answer = {
            "asked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "seconds": round(self._clock() - started, 3),
            "input_tokens": completion.input_tokens,
            "output_tokens": completion.output_tokens,
            "document_text": prompt.user,
            "answer": completion.content,
        }
        self._answers[key] = answer
        self._file.parent.mkdir(parents=True, exist_ok=True)
        # Written beside the old file first, so that stopping here cannot damage it.
        unfinished = self._file.with_suffix(".tmp")
        text = json.dumps(self._answers, indent=1, ensure_ascii=False)
        unfinished.write_text(text + "\n", encoding="utf-8")
        unfinished.replace(self._file)
        return answer


def _key(model: str, prompt: Prompt) -> str:
    return hashlib.sha256("\0".join((model, prompt.system, prompt.user)).encode()).hexdigest()


class StandIn:
    """Answers from the labels instead of reading, as a model without mistakes would.

    It measures everything around the model: OCR, numbers and dates, checks and comparisons. It
    says nothing about how well a real model reads.
    """

    model = "stand-in"

    def __init__(self) -> None:
        self.document: LabelledDocument | None = None
        self.answer_seconds = self.seconds_here = 0.0
        self.new_requests = 0

    def complete(self, prompt: Prompt, schema: dict[str, Any]) -> Completion:
        assert self.document is not None  # noqa: S101
        if "layout" in schema["properties"]:
            answer = self._sheet(prompt.user)
        else:
            answer = {"invoices": self._invoices(prompt.user)}
        return Completion(json.dumps(answer))

    def _sheet(self, text: str) -> dict[str, Any]:
        """The first sheet lists the invoices. Others show none of their numbers."""
        layouts = list(self.document.sheets.values())
        numbers = [invoice.fields["invoice_number"].text for invoice in self.document.invoices]
        is_first = len(layouts) == 1 or any(number and number in text for number in numbers)
        return layouts[0 if is_first else 1].model_dump()

    def _invoices(self, text: str) -> list[dict[str, Any]]:
        lines = [
            (int(match[1]), _plain(match[2]))
            for match in re.finditer(r"^(\d+)\| (.*)$", text, re.MULTILINE)
        ]
        # Each invoice begins at the line with its number. Without a number it is the only one.
        starts = []
        for invoice in self.document.invoices:
            number = invoice.fields["invoice_number"].text
            line = number and _line_of(number, lines)
            starts.append(line)
        if len(self.document.invoices) == 1:
            return [_answer(self.document.invoices[0], lines, continues=_is_later_part(text))]
        shown = [
            (start, invoice)
            for start, invoice in zip(starts, self.document.invoices, strict=True)
            if start is not None
        ]
        answers = []
        for index, (start, invoice) in enumerate(shown):
            # A few lines above the number belong to the invoice too: its title and supplier.
            first = max(start - 6, 0) if index else 0
            last = shown[index + 1][0] - 6 if index + 1 < len(shown) else len(lines) + 1
            own = [line for line in lines if first <= line[0] < last]
            answers.append(_answer(invoice, own, continues=False))
        return answers


def _is_later_part(text: str) -> bool:
    return text.startswith("This is a later part")


def _plain(text: str) -> str:
    return " ".join(text.split()).casefold()


def _line_of(text: str, lines: list[tuple[int, str]]) -> int | None:
    """The first line with this text, or with its beginning when it wraps."""
    wanted = _plain(text)
    for part in (wanted, " ".join(wanted.split()[:3])):
        pattern = re.compile(rf"(?<!\w){re.escape(part)}(?!\w)")
        for number, line in lines:
            if pattern.search(line):
                return number
    return None


def _answer(
    invoice: LabelledInvoice, lines: list[tuple[int, str]], continues: bool
) -> dict[str, Any]:
    def field(value: Value) -> dict[str, Any]:
        line = _line_of(value.text, lines) if value.text else None
        if value.text is None or (continues and line is None):
            return {"status": "missing", "text": None, "line": None}
        return {"status": "found", "text": value.text, "line": line}

    items = []
    seen: Counter[str] = Counter()
    for item in invoice.line_items or []:
        description = item["description"].text or ""
        remaining = [line for line in lines if line[0] > seen["line"]]
        line = _line_of(description, remaining)
        if line is None and len(invoice.line_items or []) > 40:
            continue  # On another part of a long invoice.
        seen["line"] = line or seen["line"]
        texts = {name: item[name].text for name in LINE_FIELDS}
        items.append({"line": line, "is_uncertain": False, **texts})
    return {
        "continues_previous": continues,
        **{name: field(invoice.fields[name]) for name in HEADER_FIELDS},
        "line_items": items,
    }
