"""Runs the evaluation: python -m evaluation --help"""

import argparse
import logging
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.workers.tasks import language_model
from evaluation.labels import load_dataset
from evaluation.models import RecordingClient, StandIn
from evaluation.report import write_results
from evaluation.runner import EvaluationStoppedError, run, separate_database
from evaluation.scoring import score

RESULTS = Path(__file__).parent / "results"


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evaluation",
        description="Measure accuracy and speed on the made-up documents in evaluation/dataset.",
    )
    parser.add_argument(
        "--stand-in",
        action="store_true",
        help="answer from the labels instead of asking the language model",
    )
    parser.add_argument(
        "--fresh", action="store_true", help="ask again, also where an answer is saved"
    )
    parser.add_argument(
        "--requests-per-minute", type=float, default=8, help="most requests per minute (default 8)"
    )
    arguments = parser.parse_args()
    if arguments.requests_per_minute <= 0:
        parser.error("--requests-per-minute has to be above 0")
    logging.disable(logging.WARNING)

    client: RecordingClient | StandIn
    if arguments.stand_in:
        client = StandIn()
    else:
        real = language_model()
        if real is None:
            print("No language model is set up. Add GEMINI_API_KEY to .env.", file=sys.stderr)
            return 1
        folder = RESULTS / _folder_name(real.model)
        answers = folder / "answers.json"
        if arguments.fresh:
            answers.unlink(missing_ok=True)
        client = RecordingClient(real, answers, arguments.requests_per_minute)
    print(f"Model: {client.model}. Database: {get_settings().postgres_db}_evaluation.")

    dataset = load_dataset()
    try:
        with separate_database():
            documents, pairs = run(dataset, client, report=lambda line: print(line, flush=True))
    except EvaluationStoppedError as error:
        print(
            f"\nStopped at {error}\nThe answers so far are saved. Run the same command again later "
            "to continue; they are not asked for again.",
            file=sys.stderr,
        )
        return 1
    today = datetime.now(UTC).date().isoformat()
    path = write_results(
        RESULTS / _folder_name(client.model), score(dataset, documents, pairs), client.model, today
    )
    print(f"\n{client.new_requests} new requests.\nReport: {path}")
    return 0


def _folder_name(model: str) -> str:
    return re.sub(r"[^\w.-]+", "-", model)


if __name__ == "__main__":
    raise SystemExit(main())
