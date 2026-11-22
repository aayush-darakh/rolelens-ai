import json
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.agent.checkpoint import CheckpointStore, CheckpointUnavailable
from app.api import agent, evaluation, jobs, profiles
from app.db.session import get_db


@asynccontextmanager
async def lifespan(application: FastAPI):
    store = CheckpointStore()
    application.state.checkpoint_store = store
    try:
        try:
            await run_in_threadpool(store.start)
        except CheckpointUnavailable:
            # The chat route can retry setup without blocking the rest of the API.
            pass
        yield
    finally:
        await run_in_threadpool(store.close)


app = FastAPI(
    title="RoleLens AI",
    description="Memory-aware AI job matching agent",
    version="0.1.0",
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "profiles",
            "description": (
                "Local development only. Do not publicly expose these unauthenticated "
                "endpoints as a multi-user service."
            ),
        }
    ],
)
app.include_router(profiles.router)
app.include_router(jobs.router)
app.include_router(agent.router)
app.include_router(evaluation.router)


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
async def database_connection_error(_request: Request, _error: SQLAlchemyError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database unavailable"},
    )


@app.exception_handler(RequestValidationError)
async def request_validation_error(
    _request: Request, error: RequestValidationError
) -> Response:
    details = [
        {"type": issue["type"], "loc": issue["loc"], "msg": issue["msg"]}
        for issue in error.errors()
    ]
    return Response(
        content=json.dumps({"detail": details}),
        media_type="application/json",
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    )


@app.get("/")
def root() -> dict[str, str]:
    return {
        "message": "Welcome to RoleLens AI",
        "status": "running",
    }


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {
        "status": "healthy",
        "service": "rolelens-backend",
    }


@app.get("/api/health/db")
def database_health_check(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
        vector_enabled = db.scalar(
            text(
                "SELECT EXISTS ("
                "SELECT 1 FROM pg_catalog.pg_extension WHERE extname = 'vector'"
                ")"
            )
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from None

    if not vector_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="pgvector extension unavailable",
        )

    return {"status": "healthy", "database": "reachable", "pgvector": "enabled"}
