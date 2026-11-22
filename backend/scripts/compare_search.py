import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError
from pydantic_settings import SettingsError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.schemas.search import SearchRequest
from app.search.embeddings import EmbeddingError
from app.search.hybrid import DEFAULT_CANDIDATE_LIMIT, fuse_rankings, retrieve_candidates


def print_table(title: str, columns: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    print(f"\n{title}")
    if not rows:
        print("No results.")
        return
    widths = [max(len(value) for value in column) for column in zip(columns, *rows, strict=True)]
    print(" | ".join(value.ljust(width) for value, width in zip(columns, widths, strict=True)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(value.ljust(width) for value, width in zip(row, widths, strict=True)))


def compare(db: Session, request: SearchRequest, candidate_limit: int) -> None:
    keyword, semantic = retrieve_candidates(db, request.query, candidate_limit=candidate_limit)
    fused = fuse_rankings(keyword, semantic, limit=request.limit)
    print(f"\nQuery  {request.query}")
    print_table(
        "Keyword",
        ("Rank", "Keyword score", "Title", "Company"),
        [(str(hit.rank), f"{hit.keyword_score:.6f}", hit.title, hit.company)
         for hit in keyword[:request.limit]],
    )
    print_table(
        "Semantic",
        ("Rank", "Cosine similarity", "Title", "Company"),
        [(str(rank), f"{hit.similarity_score:.6f}", hit.title, hit.company)
         for rank, hit in enumerate(semantic[:request.limit], start=1)],
    )
    print_table(
        "Hybrid RRF",
        ("Rank", "RRF score", "Keyword rank", "Semantic rank", "Title", "Company"),
        [
            (
                str(hit.rank),
                f"{hit.rrf_score:.6f}",
                str(hit.keyword_rank) if hit.keyword_rank is not None else "-",
                str(hit.semantic_rank) if hit.semantic_rank is not None else "-",
                hit.title,
                hit.company,
            )
            for hit in fused
        ],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare keyword, semantic, and hybrid job search.")
    parser.add_argument("query", nargs="+", help="Quote each natural-language search query")
    parser.add_argument("--limit", type=int, default=5, help="Rows per list (1–20)")
    parser.add_argument(
        "--candidate-limit",
        type=int,
        default=DEFAULT_CANDIDATE_LIMIT,
        help="Results collected per retrieval channel before fusion",
    )
    args = parser.parse_args()
    try:
        requests = [SearchRequest(query=query, limit=args.limit) for query in args.query]
    except ValidationError as exc:
        parser.error(exc.errors(include_input=False)[0]["msg"])
    if not args.limit <= args.candidate_limit <= 200:
        parser.error("--candidate-limit must be at least --limit and at most 200")

    try:
        for request in requests:
            with Session(get_engine()) as db:
                compare(db, request, args.candidate_limit)
    except EmbeddingError:
        print("Embedding service unavailable.", file=sys.stderr)
        return 1
    except (SettingsError, ValidationError, SQLAlchemyError):
        print("Database unavailable.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
