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
from app.api import account_auth, admin, agent, applications, authorization, candidate, candidate_assistant, evaluation, jobs, profiles, public_demo, saved_jobs
from app.core.config import public_demo_enabled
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


async def database_connection_error(_request: Request, _error: SQLAlchemyError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database unavailable"},
    )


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


def root() -> dict[str, str]:
    return {
        "message": "Welcome to RoleLens AI",
        "status": "running",
    }


def health_check() -> dict[str, str]:
    return {
        "status": "healthy",
        "service": "rolelens-backend",
    }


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


@asynccontextmanager
async def public_lifespan(_application: FastAPI):
    await run_in_threadpool(public_demo.check_database)
    yield


def create_app(*, public: bool = False) -> FastAPI:
    discovery = {"docs_url": None, "redoc_url": None, "openapi_url": None} if public else {}
    application = FastAPI(
        title="RoleLens AI", description="Memory-aware AI job matching agent", version="0.1.0",
        lifespan=public_lifespan if public else lifespan, **discovery,
    )
    if public:
        application.middleware("http")(public_demo.authenticate)
        application.include_router(public_demo.router)
    else:
        application.add_api_route("/", root)
        application.include_router(profiles.router)
        application.include_router(jobs.router)
        application.include_router(agent.router)
    application.include_router(evaluation.router)
    application.include_router(account_auth.router)
    application.include_router(authorization.router)
    application.include_router(candidate.router)
    application.include_router(candidate_assistant.router)
    application.include_router(saved_jobs.router)
    application.include_router(admin.router)
    application.include_router(applications.router)
    application.add_api_route("/api/health", health_check)
    application.add_api_route("/api/health/db", database_health_check)
    for error in (OperationalError, InterfaceError):
        application.add_exception_handler(error, database_connection_error)
    application.add_exception_handler(RequestValidationError, request_validation_error)
    return application


app = create_app(public=public_demo_enabled())
