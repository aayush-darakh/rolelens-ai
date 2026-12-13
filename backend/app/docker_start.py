"""Warm the pinned CPU model before serving requests in the Compose container."""

import os
import sys

import uvicorn
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.core.config import EMBEDDING_CACHE_DIR, EMBEDDING_MODEL_REVISION, get_settings, public_demo_enabled
from app.search.embeddings import EmbeddingError, encode_search_query


def main() -> int:
    try:
        get_settings()
    except (ValidationError, SettingsError):
        print("Database settings are unavailable. Check the mounted PostgreSQL secret.", file=sys.stderr)
        return 1

    marker = EMBEDDING_CACHE_DIR / f".ready-{EMBEDDING_MODEL_REVISION}"
    public = public_demo_enabled()
    cached = public or marker.is_file()
    if cached:
        os.environ["HF_HUB_OFFLINE"] = "1"
    print("Warming the cached local embedding model." if cached else "Preparing the pinned local embedding model.")
    try:
        encode_search_query("RoleLens embedding readiness")
        if not public:
            marker.touch()
    except (EmbeddingError, OSError):
        print("Embedding warmup failed. Check the model cache and first-start Hugging Face access.", file=sys.stderr)
        return 1
    print("Local CPU embedding model ready.")
    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
