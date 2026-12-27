"""Talks to a language model over the OpenAI-style chat API.

Gemini, Groq, OpenRouter, Mistral, Ollama and others all offer this same API, so changing the
provider only means changing settings.
"""

import json
import logging
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx2
from pydantic import BaseModel, ValidationError

from app.extraction.answers import strict_schema
from app.extraction.errors import LlmError, LlmTooLongError
from app.extraction.types import Prompt

logger = logging.getLogger(__name__)

# Providers count failed requests against the daily limit too, so there are few tries, well apart.
_MOST_TRIES = 3
_FIRST_WAIT_SECONDS = 10
_LONGEST_WAIT_SECONDS = 60


@dataclass(frozen=True)
class Completion:
    content: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class LlmClient(Protocol):
    model: str

    def complete(self, prompt: Prompt, schema: dict[str, Any]) -> Completion: ...


class ChatApiClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: int,
        patience_seconds: int,
        reasoning_effort: str = "",
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout = timeout_seconds
        # How long to keep trying one request through rate limits and outages.
        self._patience = patience_seconds
        self._reasoning_effort = reasoning_effort
        self._transport = transport
        self._sleep = sleep
        self._supports_schema = True

    def complete(self, prompt: Prompt, schema: dict[str, Any]) -> Completion:
        with httpx2.Client(
            headers=self._headers, timeout=self._timeout, transport=self._transport
        ) as http:
            response = self._send(http, self._body(prompt, schema))
            if response.status_code in (400, 422) and self._supports_schema:
                self._raise_known_error(response)
                # Not every model can be held to a schema. Describe it in the prompt instead; the
                # answer is checked against it either way.
                logger.warning(
                    "Model refused the JSON schema, using plain JSON mode",
                    extra={"reason": _error_message(response)[:500]},
                )
                self._supports_schema = False
                response = self._send(http, self._body(prompt, schema))
        if not response.is_success:
            self._raise_known_error(response)
            raise LlmError(
                "llm_request_refused",
                f"The language model refused the request (HTTP {response.status_code}): "
                f"{_error_message(response)[:300]}",
            )
        return self._read(response)

    def _body(self, prompt: Prompt, schema: dict[str, Any]) -> dict[str, Any]:
        system = prompt.system
        if self._supports_schema:
            response_format: dict[str, Any] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            }
        else:
            response_format = {"type": "json_object"}
            system += f"\n\nReturn one JSON object that follows this schema:\n{json.dumps(schema)}"
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt.user},
            ],
            "temperature": 0,
            "response_format": response_format,
        }
        if self._reasoning_effort:
            body["reasoning_effort"] = self._reasoning_effort
        return body

    def _send(self, http: httpx2.Client, body: dict[str, Any]) -> httpx2.Response:
        """Send, and wait out short rate limits and outages."""
        give_up_at = time.monotonic() + self._patience
        waited = 0.0
        attempt = 0
        while True:
            response: httpx2.Response | None = None
            try:
                response = http.post(self._url, json=body)
            except httpx2.TransportError as error:
                logger.warning("Language model unreachable", extra={"error": type(error).__name__})
            else:
                if response.status_code not in (408, 429) and response.status_code < 500:
                    return response
                logger.warning(
                    "Language model busy",
                    extra={
                        "status_code": response.status_code,
                        "reason": _error_message(response)[:500],
                    },
                )
                if response.status_code == 429 and "PerDay" in response.text:
                    raise LlmError(
                        "llm_daily_limit_reached",
                        "The daily limit of the language model is used up. Process this document "
                        "again when the limit resets; the finished parts are kept.",
                    )
            backoff = min(_FIRST_WAIT_SECONDS * 2**attempt, _LONGEST_WAIT_SECONDS)
            wait = max(_requested_wait(response), backoff * random.uniform(0.8, 1.2))  # noqa: S311
            is_too_late = time.monotonic() + wait > give_up_at or waited + wait > self._patience
            attempt += 1
            if attempt >= _MOST_TRIES or is_too_late:
                raise LlmError(
                    "llm_unavailable",
                    "The language model could not be reached or is over its rate limit.",
                    retryable=True,
                    retry_after_seconds=round(wait),
                )
            self._sleep(wait)
            waited += wait

    def _raise_known_error(self, response: httpx2.Response) -> None:
        message = _error_message(response).casefold()
        # Gemini answers 400, not 401, to a wrong key.
        if response.status_code in (401, 403) or "api key" in message or "api_key" in message:
            raise LlmError(
                "llm_key_refused",
                "The language model refused the API key. Check it in the .env file.",
            )
        if response.status_code == 404:
            raise LlmError(
                "llm_model_not_found",
                f'The language model "{self.model}" was not found. Check LLM_MODEL and '
                "LLM_BASE_URL in the .env file.",
            )
        too_long = ("context length", "context_length", "too many tokens", "token count exceeds")
        if response.status_code == 413 or any(phrase in message for phrase in too_long):
            raise LlmTooLongError

    def _read(self, response: httpx2.Response) -> Completion:
        try:
            body = response.json()
            choice = body["choices"][0]
            content = choice["message"].get("content")
            usage = body.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise LlmError(
                "llm_invalid_answer",
                "The language model sent an answer that could not be read.",
                retryable=True,
            ) from None
        if choice.get("finish_reason") == "length":
            raise LlmTooLongError
        if not content:
            raise LlmError(
                "llm_invalid_answer", "The language model sent an empty answer.", retryable=True
            )
        return Completion(content, usage.get("prompt_tokens"), usage.get("completion_tokens"))


def _error_message(response: httpx2.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, list):  # Gemini wraps its errors in a list.
            body = body[0]
        return str(body["error"]["message"])
    except (ValueError, KeyError, IndexError, TypeError):
        return response.text[:300]


def _requested_wait(response: httpx2.Response | None) -> float:
    """Seconds asked for in the Retry-After header, or in the body as Gemini does."""
    if response is None:
        return 0
    header = response.headers.get("retry-after", "")
    if re.fullmatch(r"\d+(\.\d+)?", header):
        return float(header)
    if match := re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', response.text):
        return float(match[1])
    return 0


def ask_model[Answer: BaseModel](
    client: LlmClient, prompt: Prompt, answer: type[Answer]
) -> tuple[Answer, Completion]:
    """Get an answer in the right shape. The model gets one chance to repair a wrong one."""
    schema = strict_schema(answer)
    completion = client.complete(prompt, schema)
    try:
        return parse_answer(completion.content, answer), completion
    except ValidationError as error:
        logger.warning("Model answer had the wrong shape", extra={"errors": error.error_count()})
        problems = "; ".join(
            f"{'.'.join(str(part) for part in item['loc']) or 'answer'}: {item['msg']}"
            for item in error.errors(include_input=False, include_url=False)[:10]
        )
    repair = Prompt(
        prompt.system,
        f"{prompt.user}\n\nYour last answer was not valid: {problems}\n"
        "Answer again with one complete JSON object in the required shape.",
    )
    completion = client.complete(repair, schema)
    try:
        return parse_answer(completion.content, answer), completion
    except ValidationError:
        raise LlmError(
            "llm_invalid_answer",
            "The language model did not return data in the required shape.",
            retryable=True,
        ) from None


def parse_answer[Answer: BaseModel](content: str, answer: type[Answer]) -> Answer:
    """Some models add their reasoning, or a ``` fence, around the JSON."""
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL)
    start, end = content.find("{"), content.rfind("}")
    if start >= 0:
        content = content[start : end + 1]
    return answer.model_validate_json(content)
