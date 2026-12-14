from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.api import DatabaseSession
from app.core.config import authentication_enabled
from app.schemas.constraints import InvalidHardConstraints
from app.schemas.profile import PreferenceEventRead, ProfileCreate, ProfilePatch, ProfileRead
from app.services import profile_service

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_profile(payload: ProfileCreate, db: DatabaseSession) -> ProfileRead:
    return profile_service.create_profile(db, payload)


@router.get("/{profile_id}")
def get_profile(profile_id: UUID, db: DatabaseSession) -> ProfileRead:
    profile = profile_service.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return profile


@router.patch("/{profile_id}")
def update_profile(profile_id: UUID, payload: ProfilePatch, db: DatabaseSession) -> ProfileRead:
    if authentication_enabled():
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Guest profiles are read-only")
    try:
        profile = profile_service.update_profile(db, profile_id, payload)
    except InvalidHardConstraints as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return profile


@router.get("/{profile_id}/history")
def get_profile_history(profile_id: UUID, db: DatabaseSession) -> list[PreferenceEventRead]:
    history = profile_service.get_profile_history(db, profile_id)
    if history is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return history
