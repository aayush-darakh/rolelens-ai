from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from app.api.account_auth import CANDIDATE_PREFIX, require_service
from app.api.authorization import Candidate, CandidateDatabase
from app.schemas.constraints import InvalidHardConstraints
from app.schemas.personalized import PersonalizedSearchResponse, RecommendationQuery
from app.schemas.profile import CandidateProfilePatch, CandidateProfileRead, CandidateProfileSave, PreferenceEventRead
from app.search.embeddings import EmbeddingError
from app.services import personalized_service, profile_service


def validate_url(request: Request) -> None:
    if request.query_params:
        raise HTTPException(422, "Candidate routes do not accept query parameters")


router = APIRouter(
    prefix=CANDIDATE_PREFIX, include_in_schema=False, dependencies=[Depends(require_service), Depends(validate_url)],
)


class AccountDeletion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation: Literal["DELETE MY ACCOUNT"]


async def validate_envelope(request: Request) -> None:
    # FastAPI checks each body model, while this rejects extra envelope fields.
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(422, "Invalid candidate request") from None
    if not isinstance(body, dict) or body.keys() != {"payload", "data"}:
        raise HTTPException(422, "Invalid candidate request")


@router.post("/account-delete", dependencies=[Depends(validate_envelope)], status_code=204)
def erase_account(data: AccountDeletion, account: Candidate, db: CandidateDatabase) -> None:
    if not db.scalar(text("SELECT rolelens_private.erase_candidate(:session)"), {"session": account.session_id}):
        raise HTTPException(403, "Sign in again before deleting your account")


@router.post("/profile")
def own_profile(account: Candidate, db: CandidateDatabase) -> CandidateProfileRead:
    return CandidateProfileRead.model_validate(profile_service.own_profile(db, account.account_id))


@router.post("/profile/update", dependencies=[Depends(validate_envelope)])
def update_own_profile(data: CandidateProfilePatch, account: Candidate, db: CandidateDatabase) -> CandidateProfileSave:
    try:
        return profile_service.save_own_profile(db, account.account_id, data)
    except InvalidHardConstraints as exc:
        raise HTTPException(422, str(exc)) from None


@router.post("/history")
def own_history(account: Candidate, db: CandidateDatabase) -> list[PreferenceEventRead]:
    profile = profile_service.own_profile(db, account.account_id)
    return profile_service.read_preference_history(db, profile.id)


@router.post("/recommendations", dependencies=[Depends(validate_envelope)], response_model_exclude={"profile_id"})
def recommendations(data: RecommendationQuery, account: Candidate, db: CandidateDatabase) -> PersonalizedSearchResponse:
    try:
        profile = profile_service.own_profile(db, account.account_id)
        return personalized_service.search_for_profile(db, data, profile)
    except InvalidHardConstraints as exc:
        raise HTTPException(422, str(exc)) from None
    except EmbeddingError:
        raise HTTPException(503, "Embedding service unavailable") from None
