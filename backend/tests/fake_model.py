"""Stands in for the language model, so that tests need no key and no network.

This checks how the system treats answers. It says nothing about how well a real model reads.
"""

import json
from collections.abc import Callable
from typing import Any

from app.extraction.errors import LlmError
from app.extraction.llm import Completion, ask_model
from app.extraction.types import HEADER_FIELDS, Prompt

type Reply = dict[str, Any] | str | LlmError


def found(text: str, line: int | None = None) -> dict[str, Any]:
    return {"status": "found", "text": text, "line": line}


def invoice(continues_previous: bool = False, line_items=(), **fields: Any) -> dict[str, Any]:
    """An answer for one invoice. Fields that are not given are missing."""
    missing = {"status": "missing", "text": None, "line": None}
    answers = {
        name: found(value) if isinstance(value, str) else value for name, value in fields.items()
    }
    return {
        "continues_previous": continues_previous,
        **dict.fromkeys(HEADER_FIELDS, missing),
        **answers,
        "line_items": list(line_items),
    }


def invoices(*items: dict[str, Any]) -> dict[str, Any]:
    return {"invoices": list(items)}


def sheet(layout: str, header_row: int | None = 1, **columns: str) -> dict[str, Any]:
    return {"layout": layout, "header_row": header_row, "columns": columns}


class FakeModel:
    """Gives the replies in order, or asks a function for each one."""

    model = "fake-model"

    def __init__(self, *replies: Reply, answer: Callable[[Prompt], Reply] | None = None) -> None:
        self.replies = list(replies)
        self.answer = answer
        self.prompts: list[Prompt] = []

    def complete(self, prompt: Prompt, schema: dict[str, Any]) -> Completion:
        self.prompts.append(prompt)
        reply = self.answer(prompt) if self.answer else self.replies.pop(0)
        if isinstance(reply, LlmError):
            raise reply
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return Completion(content, input_tokens=100, output_tokens=50)


def ask_with(model: FakeModel):
    return lambda prompt, answer: ask_model(model, prompt, answer)[0]
