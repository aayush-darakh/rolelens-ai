from collections.abc import Iterator
from functools import cache

from fastapi import HTTPException, status
from pydantic import ValidationError
from pydantic_settings import SettingsError
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings


@cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )


def get_db() -> Iterator[Session]:
    try:
        engine = get_engine()
    except (ValidationError, SettingsError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from None

    with Session(engine) as session:
        yield session
