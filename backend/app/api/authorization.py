from collections.abc import Iterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.account_auth import AUTH_PREFIX, AccountSession, SessionRequest, active_session, require_service
from app.db.ownership import owned_database

router = APIRouter(prefix=f"{AUTH_PREFIX}/access", include_in_schema=False)
_IDENTITY_HEADERS = ("x-user-id", "x-account-id", "x-role", "x-user-role", "x-account-role", "x-google-subject")


def authenticated_account(
    payload: SessionRequest, request: Request, _: Annotated[None, Depends(require_service)],
) -> AccountSession:
    if any(name in request.headers for name in _IDENTITY_HEADERS):
        raise HTTPException(403, "Identity headers are not accepted")
    return active_session(payload.session_id)


AuthenticatedAccount = Annotated[AccountSession, Depends(authenticated_account)]


def _require_role(account: AccountSession, role: Literal["candidate", "admin"]) -> AccountSession:
    if account.role != role:
        raise HTTPException(403, "Forbidden")
    return account


def require_candidate(account: AuthenticatedAccount) -> AccountSession:
    return _require_role(account, "candidate")


def require_admin(account: AuthenticatedAccount) -> AccountSession:
    return _require_role(account, "admin")


Candidate = Annotated[AccountSession, Depends(require_candidate)]
Administrator = Annotated[AccountSession, Depends(require_admin)]


def candidate_database(account: Candidate) -> Iterator[Session]:
    with owned_database("rolelens_candidate", account.account_id) as db:
        yield db


def admin_database(account: Administrator) -> Iterator[Session]:
    with owned_database("rolelens_admin_runtime", account.account_id) as db:
        yield db


CandidateDatabase = Annotated[Session, Depends(candidate_database, scope="function")]
AdminDatabase = Annotated[Session, Depends(admin_database, scope="function")]


@router.post("/candidate")
def candidate_access(account: Candidate, _db: CandidateDatabase):
    return {"account_id": account.account_id, "role": account.role}


@router.post("/admin")
def admin_access(account: Administrator, _db: AdminDatabase):
    return {"account_id": account.account_id, "role": account.role}
