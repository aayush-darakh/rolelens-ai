"""add multi-user ownership schema

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-14 08:14:36.831401
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0003'
down_revision: str | tuple[str, ...] | None = '0002'
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        'user_accounts',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('google_subject', sa.Text(), nullable=False),
        sa.Column('role', sa.Text(), server_default='candidate', nullable=False),
        sa.Column('status', sa.Text(), server_default='active', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("btrim(google_subject) <> ''", name=op.f('ck_user_accounts_google_subject_nonempty')),
        sa.CheckConstraint("role IN ('candidate', 'admin')", name=op.f('ck_user_accounts_valid_role')),
        sa.CheckConstraint("status IN ('active', 'disabled')", name=op.f('ck_user_accounts_valid_status')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_user_accounts')),
        sa.UniqueConstraint('google_subject', name=op.f('uq_user_accounts_google_subject')),
    )
    op.create_table(
        'admin_audit_events',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('actor_account_id', sa.Uuid(), nullable=False),
        sa.Column('target_account_id', sa.Uuid(), nullable=True),
        sa.Column('action', sa.Text(), nullable=False),
        sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("btrim(action) <> ''", name=op.f('ck_admin_audit_events_action_nonempty')),
        sa.CheckConstraint("jsonb_typeof(details) = 'object'", name=op.f('ck_admin_audit_events_details_is_object')),
        sa.ForeignKeyConstraint(['actor_account_id'], ['user_accounts.id'], name=op.f('fk_admin_audit_events_actor_account_id_user_accounts')),
        sa.ForeignKeyConstraint(['target_account_id'], ['user_accounts.id'], name=op.f('fk_admin_audit_events_target_account_id_user_accounts')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_admin_audit_events')),
    )
    op.create_index('ix_admin_audit_events_actor_account_id_created_at', 'admin_audit_events', ['actor_account_id', 'created_at'], unique=False)
    op.create_index('ix_admin_audit_events_target_account_id_created_at', 'admin_audit_events', ['target_account_id', 'created_at'], unique=False)
    op.create_table(
        'conversations',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['user_accounts.id'], name=op.f('fk_conversations_account_id_user_accounts')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_conversations')),
    )
    op.create_index('ix_conversations_account_id_updated_at', 'conversations', ['account_id', 'updated_at'], unique=False)
    op.create_table(
        'job_applications',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('job_id', sa.Uuid(), nullable=False),
        sa.Column('status', sa.Text(), server_default='planned', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('planned', 'applied', 'interviewing', 'offer', 'accepted', 'rejected', 'withdrawn')", name=op.f('ck_job_applications_valid_status')),
        sa.ForeignKeyConstraint(['account_id'], ['user_accounts.id'], name=op.f('fk_job_applications_account_id_user_accounts')),
        sa.ForeignKeyConstraint(['job_id'], ['jobs.id'], name=op.f('fk_job_applications_job_id_jobs')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_job_applications')),
        sa.UniqueConstraint('account_id', 'job_id', name=op.f('uq_job_applications_account_id_job_id')),
    )
    op.create_index('ix_job_applications_account_id_updated_at', 'job_applications', ['account_id', 'updated_at'], unique=False)
    op.create_index('ix_job_applications_job_id', 'job_applications', ['job_id'], unique=False)
    op.create_table(
        'saved_jobs',
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('job_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['user_accounts.id'], name=op.f('fk_saved_jobs_account_id_user_accounts')),
        sa.ForeignKeyConstraint(['job_id'], ['jobs.id'], name=op.f('fk_saved_jobs_job_id_jobs')),
        sa.PrimaryKeyConstraint('account_id', 'job_id', name=op.f('pk_saved_jobs')),
    )
    op.create_index('ix_saved_jobs_job_id', 'saved_jobs', ['job_id'], unique=False)
    op.add_column('user_profiles', sa.Column('account_id', sa.Uuid(), nullable=True))
    op.create_unique_constraint(op.f('uq_user_profiles_account_id'), 'user_profiles', ['account_id'])
    op.create_foreign_key(op.f('fk_user_profiles_account_id_user_accounts'), 'user_profiles', 'user_accounts', ['account_id'], ['id'])


    # Preserve the demo reader's restricted surface even with custom default grants.
    op.execute('''
        REVOKE ALL ON public.user_accounts, public.saved_jobs, public.job_applications,
            public.conversations, public.admin_audit_events FROM PUBLIC;
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rolelens_demo_reader') THEN
                REVOKE ALL ON public.user_accounts, public.saved_jobs, public.job_applications,
                    public.conversations, public.admin_audit_events FROM rolelens_demo_reader;
            END IF;
        END
        $$;
    ''')

def downgrade() -> None:
    op.drop_constraint(op.f('fk_user_profiles_account_id_user_accounts'), 'user_profiles', type_='foreignkey')
    op.drop_constraint(op.f('uq_user_profiles_account_id'), 'user_profiles', type_='unique')
    op.drop_column('user_profiles', 'account_id')
    op.drop_index('ix_saved_jobs_job_id', table_name='saved_jobs')
    op.drop_table('saved_jobs')
    op.drop_index('ix_job_applications_job_id', table_name='job_applications')
    op.drop_index('ix_job_applications_account_id_updated_at', table_name='job_applications')
    op.drop_table('job_applications')
    op.drop_index('ix_conversations_account_id_updated_at', table_name='conversations')
    op.drop_table('conversations')
    op.drop_index('ix_admin_audit_events_target_account_id_created_at', table_name='admin_audit_events')
    op.drop_index('ix_admin_audit_events_actor_account_id_created_at', table_name='admin_audit_events')
    op.drop_table('admin_audit_events')
    op.drop_table('user_accounts')
