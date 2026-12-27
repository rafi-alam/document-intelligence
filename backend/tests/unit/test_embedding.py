"""Uses the real model, which the image contains."""

import numpy as np
import pytest

from app.core.config import get_settings
from app.semantic.embedding import DIMENSIONS, LocalEmbedder


@pytest.fixture(scope="module")
def embedder():
    return LocalEmbedder(get_settings().search_model_dir, threads=2)


def test_similar_meanings_are_closest(embedder):
    items = ["Oak desk, swivel chair", "Flight and hotel in London", "Repair of a leaking pipe"]
    questions = ["office furniture", "business trip", "plumber"]
    similarity = embedder.embed(questions) @ embedder.embed(items).T
    assert similarity.argmax(axis=1).tolist() == [0, 1, 2]


def test_other_texts_in_the_batch_do_not_matter(embedder):
    texts = [f"{'long text ' * (number % 7)}invoice {number}" for number in range(70)]
    together = embedder.embed(texts)
    assert together.shape == (70, DIMENSIONS)
    alone = np.vstack([embedder.embed([text]) for text in texts])
    np.testing.assert_allclose(together, alone, atol=1e-4)
    np.testing.assert_allclose(np.linalg.norm(together, axis=1), 1, atol=1e-5)


def test_unusual_input(embedder):
    assert embedder.embed([]).shape == (0, DIMENSIONS)
    assert np.isfinite(embedder.embed(["", "\u09ac\u09be\u0982\u09b2\u09be", "1 " * 5000])).all()
