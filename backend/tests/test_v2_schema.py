from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import AdminAuditEvent, Conversation, Job, JobApplication, SavedJob, UserAccount, UserProfile


def test_v2_defaults_and_legacy_profile(db_session):
    guest = UserProfile()
    candidate = UserAccount(google_subject="google-candidate")
    job = Job(source="fixture", source_job_id="v2", title="Intern", company="Fixture", description="Example")
    db_session.add_all([guest, candidate, job])
    db_session.flush()
    assert guest.account_id is None
    assert candidate.role == "candidate"
    assert candidate.status == "active"
    admin = UserAccount(google_subject="google-admin", role="admin")
    db_session.add(admin)
    db_session.flush()
    application = JobApplication(account_id=candidate.id, job_id=job.id)
    db_session.add_all([
        UserProfile(account_id=candidate.id),
        SavedJob(account_id=candidate.id, job_id=job.id),
        application,
        Conversation(account_id=candidate.id),
        AdminAuditEvent(actor_account_id=admin.id, target_account_id=candidate.id, action="account.review"),
    ])
    db_session.flush()
    assert application.status == "planned"


def test_v2_database_rejects_duplicate_ownership_and_invalid_references(db_session):
    candidate = UserAccount(google_subject="unique-google-subject")
    job = Job(source="fixture", source_job_id="unique-owner-job", title="Intern", company="Fixture", description="Example")
    db_session.add_all([candidate, job])
    db_session.flush()
    db_session.add_all([
        UserProfile(account_id=candidate.id),
        SavedJob(account_id=candidate.id, job_id=job.id),
        JobApplication(account_id=candidate.id, job_id=job.id),
    ])
    db_session.flush()

    invalid_rows = [
        (UserAccount(google_subject=candidate.google_subject), "23505"),
        (UserAccount(google_subject="other", role="owner"), "23514"),
        (UserAccount(google_subject="third", status="pending"), "23514"),
        (UserProfile(account_id=candidate.id), "23505"),
        (SavedJob(account_id=candidate.id, job_id=job.id), "23505"),
        (JobApplication(account_id=candidate.id, job_id=job.id), "23505"),
        (JobApplication(account_id=candidate.id, job_id=uuid4()), "23503"),
        (Conversation(account_id=uuid4()), "23503"),
        (AdminAuditEvent(actor_account_id=uuid4(), action="account.review"), "23503"),
    ]
    for row, sqlstate in invalid_rows:
        with pytest.raises(IntegrityError) as failure, db_session.begin_nested():
            db_session.add(row)
            db_session.flush()
        assert failure.value.orig.sqlstate == sqlstate
