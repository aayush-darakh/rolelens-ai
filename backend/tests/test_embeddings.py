import sys
from types import ModuleType
from unittest.mock import Mock

import numpy as np
import pytest

from app.core.config import EMBEDDING_DIMENSION, EMBEDDING_MODEL_ID, EMBEDDING_MODEL_REVISION
from app.models import Job
from app.search import embeddings
from app.search.documents import build_job_document


def test_job_document_contains_only_searchable_fields() -> None:
    job = Job(
        title=" AI Engineer ",
        description="Build and evaluate models.",
        required_skills=["python", "pytorch"],
        preferred_skills=["mlflow"],
        company="Company marker",
        location="Location marker",
        work_mode="onsite",
    )
    assert build_job_document(job).splitlines() == [
        "Title: AI Engineer",
        "Required skills: python, pytorch",
        "Preferred skills: mlflow",
        "Description: Build and evaluate models.",
    ]
    assert build_job_document(Job(title="Engineer", description="Build APIs.")) == (
        "Title: Engineer\nDescription: Build APIs."
    )


def test_encoding_loads_and_reuses_cpu_model_lazily(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ROLELENS_EMBEDDING_BACKEND", raising=False)
    unit_vector = np.zeros(EMBEDDING_DIMENSION, dtype=np.float32)
    unit_vector[0] = 1
    model = Mock()
    model.get_embedding_dimension.return_value = EMBEDDING_DIMENSION
    model.encode.side_effect = lambda texts, **kwargs: np.stack([unit_vector] * len(texts))
    constructor = Mock(return_value=model)
    module = ModuleType("sentence_transformers")
    module.SentenceTransformer = constructor
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    embeddings._get_model.cache_clear()
    try:
        assert embeddings.encode_job_documents([]) == []
        constructor.assert_not_called()
        documents = embeddings.encode_job_documents(["Job one", "Job two"], batch_size=2)
        query = embeddings.encode_search_query("  Python   ")
        assert documents == [unit_vector.tolist(), unit_vector.tolist()]
        assert query == unit_vector.tolist()
        constructor.assert_called_once()
        assert constructor.call_args.args == (EMBEDDING_MODEL_ID,)
        assert constructor.call_args.kwargs["device"] == "cpu"
        assert constructor.call_args.kwargs["revision"] == EMBEDDING_MODEL_REVISION
        first, second = model.encode.call_args_list
        assert first.kwargs["batch_size"] == 2 and first.kwargs["normalize_embeddings"] is True
        assert second.args == (["Python"],) and second.kwargs["normalize_embeddings"] is True
    finally:
        embeddings._get_model.cache_clear()


@pytest.mark.parametrize(
    "vector",
    [
        [0.0] * (EMBEDDING_DIMENSION - 1),
        [float("nan")] + [0.0] * (EMBEDDING_DIMENSION - 1),
        [float("inf")] + [0.0] * (EMBEDDING_DIMENSION - 1),
        [0.0] * EMBEDDING_DIMENSION,
        [2.0] + [0.0] * (EMBEDDING_DIMENSION - 1),
        ["1"] + ["0"] * (EMBEDDING_DIMENSION - 1),
    ],
)
def test_invalid_vectors_are_rejected(vector: list[float] | list[str]) -> None:
    with pytest.raises(embeddings.EmbeddingError):
        embeddings.validate_embedding(vector)
