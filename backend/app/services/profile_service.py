import json
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models import PreferenceEvent, UserProfile
from app.schemas.constraints import HARD_CONSTRAINTS_KEY, validate_hard_constraints
from app.schemas.profile import (
    CandidateProfileRead, CandidateProfileSave, PreferenceEventRead, ProfileCreate, ProfilePatch, ProfileRead,
)


def _merge_constraints(previous: dict, update: dict) -> dict:
    merged = previous | update
    if HARD_CONSTRAINTS_KEY in update:
        stored = previous.get(HARD_CONSTRAINTS_KEY)
        incoming = update[HARD_CONSTRAINTS_KEY]
        if incoming:
            hard = (stored if isinstance(stored, dict) else {}) | incoming
            merged[HARD_CONSTRAINTS_KEY] = validate_hard_constraints(hard).model_dump(
                exclude_unset=True
            )
        elif HARD_CONSTRAINTS_KEY in previous:
            merged[HARD_CONSTRAINTS_KEY] = stored
        else:
            del merged[HARD_CONSTRAINTS_KEY]
    return merged


def create_profile(db: Session, payload: ProfileCreate) -> ProfileRead:
    with db.begin():
        profile = UserProfile(**payload.model_dump(exclude_unset=True))
        db.add(profile)
        db.flush()
        return ProfileRead.model_validate(profile)


def unowned_profile(profile_id: UUID):
    """Scope legacy profile features to profiles without an account owner."""
    return select(UserProfile).where(UserProfile.id == profile_id, UserProfile.account_id.is_(None))


def get_profile(db: Session, profile_id: UUID) -> ProfileRead | None:
    profile = db.scalar(unowned_profile(profile_id))
    return ProfileRead.model_validate(profile) if profile is not None else None


def update_profile(db: Session, profile_id: UUID, payload: ProfilePatch) -> ProfileRead | None:
    with db.begin():
        profile = db.scalar(
            unowned_profile(profile_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if profile is None:
            return None
        apply_profile_changes(db, profile, payload)
        return ProfileRead.model_validate(profile)


def apply_profile_changes(db: Session, profile: UserProfile, payload: ProfilePatch) -> bool:
    """Update a locked profile and append history in the caller's transaction."""
    changes = {}
    for field, value in payload.model_dump(exclude_unset=True).items():
        previous = getattr(profile, field)
        if field == "constraints":
            value = _merge_constraints(previous, value)
        # Python treats booleans as numbers, while JSON distinguishes them.
        if json.dumps(previous, sort_keys=True) != json.dumps(value, sort_keys=True):
            changes[field] = (previous, value)

    if not changes:
        return False
    changed_at = db.execute(select(func.clock_timestamp())).scalar_one()
    profile.updated_at = changed_at
    for field, (previous, value) in changes.items():
        setattr(profile, field, value)
        if field == "constraints":
            flag_modified(profile, field)
        db.add(PreferenceEvent(
            user_profile_id=profile.id,
            changed_field=field,
            previous_value=previous,
            new_value=value,
            changed_at=changed_at,
        ))
    db.flush()
    return True


def own_profile(db: Session, account_id: UUID, *, lock: bool = False) -> UserProfile:
    query = select(UserProfile).where(UserProfile.account_id == account_id)
    if lock:
        query = query.with_for_update()
    profile = db.scalar(query)
    if profile is not None:
        return profile

    db.execute(insert(UserProfile).values(account_id=account_id).on_conflict_do_nothing(
        index_elements=[UserProfile.account_id],
    ))
    return db.scalars(query).one()


def save_own_profile(db: Session, account_id: UUID, payload: ProfilePatch) -> CandidateProfileSave:
    profile = own_profile(db, account_id, lock=True)
    changed = apply_profile_changes(db, profile, payload)
    if profile.onboarding_completed_at is None:
        profile.onboarding_completed_at = db.execute(select(func.clock_timestamp())).scalar_one()
        db.flush()
    return CandidateProfileSave(profile=CandidateProfileRead.model_validate(profile), changed=changed)


def get_profile_history(db: Session, profile_id: UUID) -> list[PreferenceEventRead] | None:
    if db.scalar(unowned_profile(profile_id)) is None:
        return None
    return read_preference_history(db, profile_id)


def read_preference_history(db: Session, profile_id: UUID) -> list[PreferenceEventRead]:
    events = db.scalars(
        select(PreferenceEvent)
        .where(PreferenceEvent.user_profile_id == profile_id)
        .order_by(PreferenceEvent.changed_at, PreferenceEvent.id)
    )
    return [PreferenceEventRead.model_validate(event) for event in events]
