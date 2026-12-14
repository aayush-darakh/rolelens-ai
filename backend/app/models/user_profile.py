from datetime import datetime
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableDict, MutableList
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class UserProfile(TimestampMixin, Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint(
            "jsonb_typeof(preferred_roles) = 'array'", name="preferred_roles_is_array"
        ),
        CheckConstraint(
            "jsonb_typeof(candidate_skills) = 'array'", name="candidate_skills_is_array"
        ),
        CheckConstraint(
            "jsonb_typeof(location_preferences) = 'array'",
            name="location_preferences_is_array",
        ),
        CheckConstraint(
            "jsonb_typeof(work_mode_preferences) = 'array'",
            name="work_mode_preferences_is_array",
        ),
        CheckConstraint(
            "jsonb_typeof(constraints) = 'object'", name="constraints_is_object"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=func.gen_random_uuid()
    )
    account_id: Mapped[UUID | None] = mapped_column(ForeignKey("user_accounts.id"), unique=True)
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    preferred_roles: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(JSONB), server_default=text("'[]'::jsonb")
    )
    candidate_skills: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(JSONB), server_default=text("'[]'::jsonb")
    )
    location_preferences: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(JSONB), server_default=text("'[]'::jsonb")
    )
    work_mode_preferences: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(JSONB), server_default=text("'[]'::jsonb")
    )
    constraints: Mapped[dict[str, JsonValue]] = mapped_column(
        MutableDict.as_mutable(JSONB), server_default=text("'{}'::jsonb")
    )
