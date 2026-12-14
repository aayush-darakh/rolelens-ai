import json
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models import PreferenceEvent, UserProfile
from app.schemas.constraints import HARD_CONSTRAINTS_KEY, validate_hard_constraints
from app.schemas.profile import PreferenceEventRead, ProfileCreate, ProfilePatch, ProfileRead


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

        changes = {}
        for field, value in payload.model_dump(exclude_unset=True).items():
            previous = getattr(profile, field)
            if field == "constraints":
                value = _merge_constraints(previous, value)
            # Python treats booleans as numbers, while JSON distinguishes them.
            if json.dumps(previous, sort_keys=True) != json.dumps(value, sort_keys=True):
                changes[field] = (previous, value)

        if changes:
            changed_at = db.execute(select(func.clock_timestamp())).scalar_one()
            profile.updated_at = changed_at
            for field, (previous, value) in changes.items():
                setattr(profile, field, value)
                if field == "constraints":
                    flag_modified(profile, field)
                db.add(
                    PreferenceEvent(
                        user_profile_id=profile.id,
                        changed_field=field,
                        previous_value=previous,
                        new_value=value,
                        changed_at=changed_at,
                    )
                )
            db.flush()
        return ProfileRead.model_validate(profile)


def get_profile_history(db: Session, profile_id: UUID) -> list[PreferenceEventRead] | None:
    if db.scalar(unowned_profile(profile_id)) is None:
        return None
    events = db.scalars(
        select(PreferenceEvent)
        .where(PreferenceEvent.user_profile_id == profile_id)
        .order_by(PreferenceEvent.changed_at, PreferenceEvent.id)
    )
    return [PreferenceEventRead.model_validate(event) for event in events]
