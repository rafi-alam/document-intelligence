import json

import httpx2
import pytest

from app.extraction.answers import InvoicesAnswer, SheetAnswer, strict_schema
from app.extraction.errors import LlmError, LlmTooLongError
from app.extraction.llm import ChatApiClient, ask_model
from app.extraction.types import Prompt
from tests.fake_model import FakeModel, invoice, invoices

PROMPT = Prompt("system", "user")


def answer(content='{"invoices": []}', finish_reason="stop"):
    return httpx2.Response(
        200,
        json={
            "choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        },
    )


def gemini_error(status, message, **headers):
    return httpx2.Response(status, json=[{"error": {"message": message}}], headers=headers)


class Server:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
        self.waits = []

    def __call__(self, request):
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def complete(self):
        client = ChatApiClient(
            "https://llm.example/v1/",
            "secret-key",
            "some-model",
            timeout_seconds=5,
            patience_seconds=60,
            reasoning_effort="low",
            transport=httpx2.MockTransport(self),
            sleep=self.waits.append,
        )
        return client.complete(PROMPT, strict_schema(InvoicesAnswer))

    def body(self, index=-1):
        return json.loads(self.requests[index].content)


def test_request_and_answer():
    server = Server(answer())
    completion = server.complete()
    assert completion.content == '{"invoices": []}'
    assert (completion.input_tokens, completion.output_tokens) == (10, 5)
    assert str(server.requests[0].url) == "https://llm.example/v1/chat/completions"
    assert server.requests[0].headers["authorization"] == "Bearer secret-key"
    body = server.body()
    assert body["model"] == "some-model"
    assert body["reasoning_effort"] == "low"
    assert body["response_format"]["json_schema"]["strict"] is True


def test_model_without_schema_support_gets_the_schema_in_the_prompt():
    server = Server(gemini_error(400, "response_format is not supported"), answer())
    server.complete()
    assert server.body()["response_format"] == {"type": "json_object"}
    assert '"line_items"' in server.body()["messages"][0]["content"]


def test_short_limits_are_waited_out():
    busy = httpx2.Response(429, text='{"error": {"details": [{"retryDelay": "17s"}]}}')
    server = Server(
        busy,
        httpx2.ConnectError("down"),
        answer(),
    )
    server.complete()
    assert server.waits[0] == 17
    assert server.waits[1] >= 16
    assert len(server.requests) == 3


def test_outage_does_not_use_up_the_daily_limit():
    server = Server(*[gemini_error(503, "overloaded")] * 10)
    with pytest.raises(LlmError) as error:
        server.complete()
    assert error.value.retryable
    assert len(server.requests) == 3


def test_long_limits_go_back_to_the_queue():
    server = Server(httpx2.Response(429, headers={"Retry-After": "600"}))
    with pytest.raises(LlmError) as error:
        server.complete()
    assert error.value.retryable
    assert error.value.retry_after_seconds == 600
    assert server.waits == []


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx2.Response(401, text="no"), "llm_key_refused"),
        (gemini_error(400, "Please pass a valid API key"), "llm_key_refused"),
        (gemini_error(404, "no such model"), "llm_model_not_found"),
        (
            httpx2.Response(429, text='{"quotaId": "GenerateRequestsPerDayPerProject"}'),
            "llm_daily_limit_reached",
        ),
    ],
)
def test_errors_that_waiting_does_not_solve(response, code):
    server = Server(response)
    with pytest.raises(LlmError) as error:
        server.complete()
    assert error.value.code == code
    assert not error.value.retryable
    assert "secret-key" not in error.value.message


@pytest.mark.parametrize(
    "response",
    [
        answer('{"invoices": [', "length"),
        httpx2.Response(413, text="too large"),
        gemini_error(400, "The input token count exceeds the maximum"),
    ],
)
def test_too_long(response):
    with pytest.raises(LlmTooLongError):
        Server(response).complete()


def test_wrong_shape_gets_one_repair():
    model = FakeModel('{"invoices": "none"}', invoices())
    parsed, _ = ask_model(model, PROMPT, InvoicesAnswer)
    assert parsed.invoices == []
    assert "invoices: " in model.prompts[1].user

    with pytest.raises(LlmError) as error:
        ask_model(FakeModel("sorry", "sorry"), PROMPT, InvoicesAnswer)
    assert error.value.code == "llm_invalid_answer"


def test_reasoning_and_fences_around_the_json_are_ignored():
    content = f"<think>maybe {{}}</think>```json\n{json.dumps(invoices(invoice(total='5')))}\n```"
    parsed, _ = ask_model(FakeModel(content), PROMPT, InvoicesAnswer)
    assert parsed.invoices[0].total.text == "5"


@pytest.mark.parametrize("shape", [InvoicesAnswer, SheetAnswer])
def test_schema_meets_the_rules_of_strict_modes(shape):
    def check(node):
        assert "$ref" not in node
        assert "anyOf" not in node
        if "properties" in node:
            assert node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])
            for child in node["properties"].values():
                check(child)
        if "items" in node:
            check(node["items"])

    check(strict_schema(shape))
