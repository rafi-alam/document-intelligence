"""Turns text into vectors, so that texts with a similar meaning get similar vectors.

The model runs on this computer: there is no daily limit, and no text is sent anywhere.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np
import onnxruntime
from tokenizers import Padding, Tokenizer, Truncation

# all-MiniLM-L6-v2. Vectors of different models cannot be compared, so another model needs a
# migration that empties page_passages and document_pages.indexed_at. The files come from the
# Dockerfile.
DIMENSIONS = 384
# The model was trained on texts up to this length. A passage is almost always shorter.
_MOST_TOKENS = 256
_BATCH_SIZE = 32


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """One row of length 1 with DIMENSIONS numbers for each text."""
        ...


class LocalEmbedder:
    def __init__(self, model_dir: Path, threads: int) -> None:
        tokenizer = Tokenizer.from_file(model_dir / "tokenizer.json")
        tokenizer.truncation = Truncation(_MOST_TOKENS)
        tokenizer.padding = Padding()
        self._tokenizer = tokenizer.compile()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        self._session = onnxruntime.InferenceSession(
            model_dir / "model.onnx", options, providers=["CPUExecutionProvider"]
        )

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        vectors = np.empty((len(texts), DIMENSIONS), dtype=np.float32)
        # Texts of similar length together, because short ones are filled up to the longest.
        order = sorted(range(len(texts)), key=lambda index: len(texts[index]))
        for start in range(0, len(order), _BATCH_SIZE):
            batch = order[start : start + _BATCH_SIZE]
            vectors[batch] = self._embed_batch([texts[index] for index in batch])
        return vectors

    def _embed_batch(self, texts: list[str]) -> np.ndarray:
        encodings = self._tokenizer.encode_batch(texts)
        ids = np.array([encoding.ids for encoding in encodings], dtype=np.int64)
        mask = np.array([encoding.attention_mask for encoding in encodings], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        [tokens] = self._session.run(None, inputs)
        # The model is made for the average of its tokens, leaving out the filling.
        sums = (tokens * mask[..., None]).sum(axis=1)
        return sums / np.linalg.norm(sums, axis=1, keepdims=True)
