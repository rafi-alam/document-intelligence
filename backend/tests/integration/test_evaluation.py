"""The evaluation from start to end, with a few documents and without a language model."""

import json

import pytest

from app.extraction.errors import LlmError
from evaluation.labels import load_dataset
from evaluation.models import RecordingClient, StandIn
from evaluation.report import write_results
from evaluation.runner import EvaluationStoppedError, run
from evaluation.scoring import score


def test_stand_in_run(sessions, tmp_path):
    dataset = load_dataset().only(
        "cleaning-two-invoices.pdf",
        "freight.pdf",
        "freight-again.pdf",
        "list-with-mistakes.xlsx",
        "letter.pdf",
        "program.pdf",
        "damaged.pdf",
    )
    documents, pairs = run(dataset, StandIn())
    result = score(dataset, documents, pairs)
    assert {d.file: d.error for d in documents} == {d.file: d.error for d in dataset.documents}
    assert all(i.header_correct and i.items_correct is not False for i in result.invoices)
    assert all(i.expected_problems == i.reported_problems for i in result.invoices)
    assert (len(result.pairs_found), result.pairs_false) == (2, [])
    assert not result.invented

    report = write_results(tmp_path, result, StandIn.model, "2026-12-28").read_text("utf-8")
    assert "This is not the accuracy of AI extraction" in report
    details = json.loads((tmp_path / "results.json").read_text("utf-8"))
    assert len(details["invoices"]) == 9


def test_run_stops_when_the_model_cannot_be_used(sessions, tmp_path):
    class UsedUpModel:
        model = "real"

        def complete(self, prompt, schema):
            raise LlmError("llm_daily_limit_reached", "The daily limit is used up.")

    client = RecordingClient(UsedUpModel(), tmp_path / "answers.json", 600)
    with pytest.raises(EvaluationStoppedError, match="daily limit"):
        run(load_dataset().only("chairs.pdf"), client)
