from collections.abc import Sequence

from sqlalchemy import Text, bindparam, cast, func, literal_column, select, true
from sqlalchemy.dialects.postgresql import TSQUERY, array
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE
from app.schemas.search import LexicalJobResult, LexicalSearchResponse, SearchRequest

ENGLISH_CONFIG = literal_column("'pg_catalog.english'::regconfig")


def lexical_candidates(
    db: Session, query: str, *, limit: int, conditions: Sequence[ColumnElement[bool]] = ()
) -> list[LexicalJobResult]:
    document = func.to_tsvector(ENGLISH_CONFIG, bindparam("search_text", query, type_=Text()))
    terms = (
        func.unnest(func.tsvector_to_array(document))
        .table_valued("term")
        .render_derived(name="terms")
    )
    # A one-lexeme tsvector applies PostgreSQL quoting before we add the fixed OR operator.
    quoted_term = cast(func.array_to_tsvector(array([terms.c.term], type_=Text)), Text)
    # With no searchable lexemes the aggregate is NULL, so the match yields no rows.
    search = (
        select(cast(func.string_agg(quoted_term, " | "), TSQUERY).label("terms"))
        .select_from(terms)
        .cte("search")
    )
    score = func.ts_rank(Job.search_vector, search.c.terms).label("keyword_score")
    rows = db.execute(
        select(
            Job.id.label("job_id"),
            Job.title,
            Job.company,
            Job.location,
            Job.work_mode,
            Job.employment_type,
            (Job.source == SYNTHETIC_SOURCE).label("is_synthetic"),
            score,
        )
        .select_from(Job)
        .join(search, true())
        .where(Job.is_active.is_(True), Job.search_vector.bool_op("@@")(search.c.terms), *conditions)
        .order_by(score.desc(), Job.id)
        .limit(limit)
    ).mappings()
    return [LexicalJobResult(**row, rank=rank) for rank, row in enumerate(rows, start=1)]


def search_lexical(db: Session, request: SearchRequest) -> LexicalSearchResponse:
    results = lexical_candidates(db, request.query, limit=request.limit)
    return LexicalSearchResponse(query=request.query, results=results, total_returned=len(results))
