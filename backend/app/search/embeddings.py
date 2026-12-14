from __future__ import annotations

import os
from collections.abc import Sequence
from functools import cache
from math import hypot, isclose
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

from app.core.config import (
    EMBEDDING_CACHE_DIR,
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL_ID,
    EMBEDDING_MODEL_REVISION,
)
from app.search.onnx_embeddings import OnnxMiniLM

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

DEFAULT_BATCH_SIZE = 32
_inference_lock = Lock()


class EmbeddingError(RuntimeError):
    """Encoding failed or produced an invalid vector."""


class ModelUnavailable(EmbeddingError):
    """The configured embedding model could not be loaded."""


@cache
def _get_model() -> SentenceTransformer | OnnxMiniLM:
    try:
        if os.environ.get("ROLELENS_EMBEDDING_BACKEND") == "onnx":
            artifacts = os.environ.get("ROLELENS_ONNX_ARTIFACTS")
            return OnnxMiniLM(Path(artifacts) if artifacts else None)
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(
            EMBEDDING_MODEL_ID,
            revision=EMBEDDING_MODEL_REVISION,
            device="cpu",
            cache_folder=str(EMBEDDING_CACHE_DIR),
            trust_remote_code=False,
            token=False,
            model_kwargs={"use_safetensors": True},
        )
        if model.get_embedding_dimension() != EMBEDDING_DIMENSION:
            raise ValueError("Unexpected model embedding dimension")
    except Exception as exc:
        raise ModelUnavailable("The embedding model could not be loaded") from exc
    return model


def validate_embedding(vector: object) -> list[float]:
    import numpy as np

    try:
        values = np.asarray(vector)
    except (TypeError, ValueError):
        raise EmbeddingError("Embedding must be a real-valued vector") from None
    if values.shape != (EMBEDDING_DIMENSION,) or values.dtype.kind not in "fiu":
        raise EmbeddingError(f"Embedding must contain {EMBEDDING_DIMENSION} real numbers")
    if not np.isfinite(values).all():
        raise EmbeddingError("Embedding values must be finite")
    if not isclose(hypot(*values), 1.0, rel_tol=0, abs_tol=1e-5):
        raise EmbeddingError("Embedding must have unit length")
    return values.astype(np.float32, copy=False).tolist()


def _encode_texts(texts: Sequence[str], batch_size: int) -> list[list[float]]:
    if not texts:
        return []
    if batch_size < 1 or any(not text.strip() for text in texts):
        raise EmbeddingError("Encoding requires nonempty text and a positive batch size")

    # Tokenizer state and model initialization are shared by request threads.
    with _inference_lock:
        model = _get_model()
        try:
            vectors = model.encode(texts, batch_size) if isinstance(model, OnnxMiniLM) else model.encode(
                list(texts),
                batch_size=batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except Exception as exc:
            raise EmbeddingError("Embedding inference failed") from exc

    if getattr(vectors, "shape", None) != (len(texts), EMBEDDING_DIMENSION):
        raise EmbeddingError("Model returned an unexpected embedding shape")
    return [validate_embedding(vector) for vector in vectors]


def encode_job_documents(
    documents: Sequence[str], *, batch_size: int = DEFAULT_BATCH_SIZE
) -> list[list[float]]:
    return _encode_texts(documents, batch_size)


def encode_search_query(query: str) -> list[float]:
    return _encode_texts([query.strip()], batch_size=1)[0]
