from datetime import date, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class UserAccount(TimestampMixin, Base):
    __tablename__ = "user_accounts"
    __table_args__ = (
        CheckConstraint("btrim(google_subject) <> ''", name="google_subject_nonempty"),
        CheckConstraint("role IN ('candidate', 'admin')", name="valid_role"),
        CheckConstraint("status IN ('active', 'disabled')", name="valid_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=func.gen_random_uuid())
    google_subject: Mapped[str] = mapped_column(Text, unique=True)
    role: Mapped[str] = mapped_column(Text, server_default="candidate")
    status: Mapped[str] = mapped_column(Text, server_default="active")


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("ix_auth_sessions_account_id", "account_id"),
        Index("ix_auth_sessions_expires_at", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=func.gen_random_uuid())
    account_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccountDetails(Base):
    __tablename__ = "account_details"

    account_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id", ondelete="CASCADE"), primary_key=True)
    first_name: Mapped[str | None] = mapped_column(String(80))
    surname: Mapped[str | None] = mapped_column(String(80))
    birthdate: Mapped[date | None] = mapped_column(Date)


class SavedJob(Base):
    __tablename__ = "saved_jobs"
    __table_args__ = (Index("ix_saved_jobs_job_id", "job_id"),)

    account_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), primary_key=True)
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class JobApplication(TimestampMixin, Base):
    __tablename__ = "job_applications"
    __table_args__ = (
        UniqueConstraint("account_id", "job_id"),
        CheckConstraint(
            "status IN ('planned', 'applied', 'assessment', 'interviewing', 'offer', 'accepted', 'rejected', 'withdrawn')",
            name="valid_status",
        ),
        CheckConstraint("job_id IS NOT NULL OR (company IS NOT NULL AND title IS NOT NULL AND btrim(company) <> '' AND btrim(title) <> '')",
                        name="external_details"),
        Index("ix_job_applications_job_id", "job_id"),
        Index("ix_job_applications_account_id_updated_at", "account_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=func.gen_random_uuid())
    account_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id"))
    status: Mapped[str] = mapped_column(Text, server_default="planned")
    company: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    external_url: Mapped[str | None] = mapped_column(Text)
    applied_on: Mapped[date | None] = mapped_column(Date)
    deadline: Mapped[date | None] = mapped_column(Date)
    next_event_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_account_id_updated_at", "account_id", "updated_at"),
        Index("ix_conversations_account_id_created_at_id", "account_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=func.gen_random_uuid())
    account_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    title: Mapped[str] = mapped_column(Text, server_default="New conversation")


class AdminAuditEvent(Base):
    __tablename__ = "admin_audit_events"
    __table_args__ = (
        CheckConstraint("btrim(action) <> ''", name="action_nonempty"),
        CheckConstraint("jsonb_typeof(details) = 'object'", name="details_is_object"),
        Index("ix_admin_audit_events_actor_account_id_created_at", "actor_account_id", "created_at"),
        Index("ix_admin_audit_events_target_account_id_created_at", "target_account_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=func.gen_random_uuid())
    actor_account_id: Mapped[UUID | None] = mapped_column(ForeignKey("user_accounts.id"))
    target_account_id: Mapped[UUID | None] = mapped_column(ForeignKey("user_accounts.id"))
    action: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
