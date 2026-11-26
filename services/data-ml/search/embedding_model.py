from __future__ import annotations

import os
import threading
from typing import Any

import numpy as np


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384

_model: Any | None = None
_model_lock = threading.Lock()


def get_embedding_model() -> Any:
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is None:
            import torch
            from sentence_transformers import SentenceTransformer

            torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
            model = SentenceTransformer(MODEL_NAME, device="cpu")
            dimension = model.get_embedding_dimension()
            if dimension != EMBEDDING_DIMENSION:
                raise RuntimeError(
                    f"{MODEL_NAME} returned {dimension} dimensions; expected {EMBEDDING_DIMENSION}"
                )
            _model = model
    return _model


def encode_texts(texts: list[str], batch_size: int = 16) -> np.ndarray:
    if not texts:
        return np.empty((0, EMBEDDING_DIMENSION), dtype=np.float32)
    model = get_embedding_model()
    embeddings = model.encode(
        texts,
        batch_size=max(1, min(batch_size, len(texts))),
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    result = np.asarray(embeddings, dtype=np.float32)
    if result.shape != (len(texts), EMBEDDING_DIMENSION):
        raise RuntimeError(
            f"{MODEL_NAME} produced shape {result.shape}; expected "
            f"({len(texts)}, {EMBEDDING_DIMENSION})"
        )
    return result
