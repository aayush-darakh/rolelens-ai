from logging.config import fileConfig
from typing import Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from pgvector.sqlalchemy import VECTOR

import app.models  # Register all ORM tables with Base.metadata.
from app.db.base import Base
from app.db.session import get_engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)


def render_item(
    kind: str, item: object, autogen_context: AutogenContext
) -> str | Literal[False]:
    if kind == "type" and isinstance(item, VECTOR):
        autogen_context.imports.add("from pgvector.sqlalchemy import VECTOR")
        return f"VECTOR({item.dim!r})"
    return False


def run_migrations_offline() -> None:
    context.configure(
        dialect_name="postgresql",
        target_metadata=Base.metadata,
        literal_binds=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with get_engine().connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            compare_server_default=True,
            render_item=render_item,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
