from datetime import datetime
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import DateTime, ForeignKey, Index, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PreferenceEvent(Base):
    __tablename__ = "preference_events"
    __table_args__ = (
        Index(
            "ix_preference_events_user_profile_id_changed_at", "user_profile_id", "changed_at"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=func.gen_random_uuid()
    )
    user_profile_id: Mapped[UUID] = mapped_column(ForeignKey("user_profiles.id"))
    changed_field: Mapped[str] = mapped_column(Text)
    previous_value: Mapped[JsonValue] = mapped_column(JSONB, nullable=False)
    new_value: Mapped[JsonValue] = mapped_column(JSONB, nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
