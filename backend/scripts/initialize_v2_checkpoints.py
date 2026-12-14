"""Prepare the private LangGraph schema as the migration owner."""

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import connect
from psycopg.rows import dict_row

from app.core.config import get_settings


def main() -> None:
    url = get_settings().database_url
    kwargs = url.translate_connect_args(username="user", database="dbname")
    with connect(**kwargs, **url.query, autocommit=True, row_factory=dict_row, connect_timeout=5) as db:
        db.execute("CREATE SCHEMA IF NOT EXISTS rolelens_v2_checkpoints")
        db.execute("SET search_path TO rolelens_v2_checkpoints, pg_catalog")
        PostgresSaver(db).setup()


if __name__ == "__main__":
    main()
