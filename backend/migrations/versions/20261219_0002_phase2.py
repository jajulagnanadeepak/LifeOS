"""phase2: projects, recurrence, calendar, focus, knowledge vault, documents + RAG, AI chat,
learning, career, finance v2, automations, notification dedupe and delivery, restore jobs.

The Phase 1 `expenses` table is renamed to `transactions` (rows are kept).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-19 02:46:09.549727
"""

from collections.abc import Sequence

import sqlalchemy as sa
import pgvector.sqlalchemy
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('ai_conversations',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('mode', sa.String(length=12), nullable=False),
    sa.Column('document_ids', sa.JSON(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_ai_conversations_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_conversations'))
    )
    op.create_index('ix_ai_conversations_user_updated', 'ai_conversations', ['user_id', 'updated_at'], unique=False)
    op.create_table('automations',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('trigger_type', sa.String(length=20), nullable=False),
    sa.Column('trigger_config', sa.JSON(), nullable=False),
    sa.Column('action_type', sa.String(length=24), nullable=False),
    sa.Column('action_config', sa.JSON(), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('next_run_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('run_count', sa.Integer(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action_type IN ('create_notification','create_task','create_reminder','generate_summary')", name=op.f('ck_automations_action')),
    sa.CheckConstraint("trigger_type IN ('schedule','task_due','subscription_due','manual')", name=op.f('ck_automations_trigger')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_automations_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_automations'))
    )
    op.create_index('ix_automations_due', 'automations', ['enabled', 'next_run_at'], unique=False)
    op.create_table('bookmarks',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('url', sa.String(length=2000), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('category', sa.String(length=60), nullable=True),
    sa.Column('tags', sa.JSON(), nullable=False),
    sa.Column('is_favorite', sa.Boolean(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_bookmarks_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bookmarks'))
    )
    op.create_index('ix_bookmarks_user_created', 'bookmarks', ['user_id', 'created_at'], unique=False)
    op.create_table('briefing_dismissals',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('item_key', sa.String(length=120), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_briefing_dismissals_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_briefing_dismissals'))
    )
    op.create_index('uq_briefing_dismissals', 'briefing_dismissals', ['user_id', 'day', 'item_key'], unique=True)
    op.create_table('budgets',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('month', sa.String(length=7), nullable=True),
    sa.Column('category', sa.String(length=40), nullable=True),
    sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('amount > 0', name=op.f('ck_budgets_amount_positive')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_budgets_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_budgets'))
    )
    op.create_index('uq_budgets_user_month_category', 'budgets', ['user_id', sa.literal_column("coalesce(month, '')"), sa.literal_column("coalesce(category, '')")], unique=True)
    op.create_table('documents',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('original_filename', sa.String(length=300), nullable=False),
    sa.Column('extension', sa.String(length=10), nullable=False),
    sa.Column('content_type', sa.String(length=120), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('storage_key', sa.String(length=300), nullable=False),
    sa.Column('folder', sa.String(length=100), nullable=True),
    sa.Column('tags', sa.JSON(), nullable=False),
    sa.Column('is_favorite', sa.Boolean(), nullable=False),
    sa.Column('page_count', sa.Integer(), nullable=True),
    sa.Column('text_status', sa.String(length=12), nullable=False),
    sa.Column('text_error', sa.String(length=300), nullable=True),
    sa.Column('text_chars', sa.Integer(), nullable=True),
    sa.Column('indexed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("text_status IN ('pending','processing','ready','failed','unsupported')", name=op.f('ck_documents_text_status')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_documents_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_documents')),
    sa.UniqueConstraint('storage_key', name=op.f('uq_documents_storage_key'))
    )
    op.create_index('ix_documents_user_created', 'documents', ['user_id', 'created_at'], unique=False)
    op.create_table('finance_categories',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=40), nullable=False),
    sa.Column('kind', sa.String(length=7), nullable=False),
    sa.Column('color', sa.String(length=20), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('expense','income')", name=op.f('ck_finance_categories_kind')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_finance_categories_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_categories'))
    )
    op.create_index('uq_finance_categories_user_kind_name', 'finance_categories', ['user_id', 'kind', 'name'], unique=True)
    op.create_table('interview_questions',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('question', sa.Text(), nullable=False),
    sa.Column('topic', sa.String(length=100), nullable=True),
    sa.Column('answer', sa.Text(), nullable=True),
    sa.Column('difficulty', sa.String(length=6), nullable=True),
    sa.Column('confidence', sa.Integer(), nullable=False),
    sa.Column('times_practiced', sa.Integer(), nullable=False),
    sa.Column('last_practiced_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('confidence BETWEEN 0 AND 5', name=op.f('ck_interview_questions_confidence')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_interview_questions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_interview_questions'))
    )
    op.create_table('knowledge_chunks',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('source_type', sa.String(length=10), nullable=False),
    sa.Column('source_id', sa.UUID(), nullable=False),
    sa.Column('chunk_index', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('location', sa.String(length=60), nullable=True),
    sa.Column('tsv', postgresql.TSVECTOR(), sa.Computed("to_tsvector('simple', coalesce(title, '') || ' ' || content)", persisted=True), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=768), nullable=True),
    sa.Column('embedded_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.CheckConstraint("source_type IN ('note','document')", name=op.f('ck_knowledge_chunks_source_type')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_knowledge_chunks_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_knowledge_chunks'))
    )
    op.create_index('ix_knowledge_chunks_source', 'knowledge_chunks', ['source_type', 'source_id'], unique=False)
    op.create_index('ix_knowledge_chunks_tsv', 'knowledge_chunks', ['tsv'], unique=False, postgresql_using='gin')
    op.create_index('ix_knowledge_chunks_user', 'knowledge_chunks', ['user_id'], unique=False)
    op.create_table('projects',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('color', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('deadline', sa.Date(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active','on_hold','completed','archived')", name=op.f('ck_projects_status')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_projects_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_projects'))
    )
    op.create_index('ix_projects_user_status', 'projects', ['user_id', 'status'], unique=False)
    op.create_table('restore_jobs',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('storage_key', sa.String(length=300), nullable=False),
    sa.Column('filename', sa.String(length=300), nullable=False),
    sa.Column('preview', sa.JSON(), nullable=False),
    sa.Column('result', sa.JSON(), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('staged','completed','failed','expired')", name=op.f('ck_restore_jobs_status')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_restore_jobs_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_restore_jobs'))
    )
    op.create_table('skills',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('category', sa.String(length=60), nullable=True),
    sa.Column('current_level', sa.Integer(), nullable=False),
    sa.Column('target_level', sa.Integer(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('resources', sa.JSON(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('current_level BETWEEN 0 AND 10 AND target_level BETWEEN 1 AND 10', name=op.f('ck_skills_levels')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_skills_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_skills'))
    )
    op.create_table('subscriptions',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('billing_cycle', sa.String(length=10), nullable=False),
    sa.Column('next_payment_date', sa.Date(), nullable=False),
    sa.Column('category', sa.String(length=40), nullable=False),
    sa.Column('payment_method', sa.String(length=40), nullable=True),
    sa.Column('remind_days_before', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('url', sa.String(length=2000), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("billing_cycle IN ('weekly','monthly','quarterly','yearly')", name=op.f('ck_subscriptions_cycle')),
    sa.CheckConstraint('amount > 0', name=op.f('ck_subscriptions_amount_positive')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_subscriptions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_subscriptions'))
    )
    op.create_index('ix_subscriptions_user_next', 'subscriptions', ['user_id', 'next_payment_date'], unique=False)
    op.create_table('ai_messages',
    sa.Column('conversation_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('role', sa.String(length=10), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('sources', sa.JSON(), nullable=False),
    sa.Column('actions', sa.JSON(), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=True),
    sa.Column('input_tokens', sa.Integer(), nullable=True),
    sa.Column('output_tokens', sa.Integer(), nullable=True),
    sa.Column('error', sa.String(length=300), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['conversation_id'], ['ai_conversations.id'], name=op.f('fk_ai_messages_conversation_id_ai_conversations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_ai_messages_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_messages'))
    )
    op.create_index('ix_ai_messages_conversation_created', 'ai_messages', ['conversation_id', 'created_at'], unique=False)
    op.create_table('automation_runs',
    sa.Column('automation_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('run_key', sa.String(length=200), nullable=False),
    sa.Column('status', sa.String(length=8), nullable=False),
    sa.Column('message', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.CheckConstraint("status IN ('running','success','failed','skipped')", name=op.f('ck_automation_runs_status')),
    sa.ForeignKeyConstraint(['automation_id'], ['automations.id'], name=op.f('fk_automation_runs_automation_id_automations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_automation_runs_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_automation_runs'))
    )
    op.create_index('uq_automation_runs_key', 'automation_runs', ['automation_id', 'run_key'], unique=True)
    op.create_table('document_texts',
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_document_texts_document_id_documents'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_document_texts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('document_id', name=op.f('pk_document_texts'))
    )
    op.create_table('learning_goals',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('skill_id', sa.UUID(), nullable=True),
    sa.Column('target_date', sa.Date(), nullable=True),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('progress', sa.Integer(), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active','paused','completed')", name=op.f('ck_learning_goals_status')),
    sa.CheckConstraint('progress BETWEEN 0 AND 100', name=op.f('ck_learning_goals_progress')),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], name=op.f('fk_learning_goals_skill_id_skills'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_learning_goals_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_learning_goals'))
    )
    op.create_table('notification_deliveries',
    sa.Column('notification_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('channel', sa.String(length=10), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('error', sa.String(length=300), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['notification_id'], ['notifications.id'], name=op.f('fk_notification_deliveries_notification_id_notifications'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_notification_deliveries_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notification_deliveries'))
    )
    op.create_index(op.f('ix_notification_deliveries_notification_id'), 'notification_deliveries', ['notification_id'], unique=False)
    op.create_index('ix_notification_deliveries_status', 'notification_deliveries', ['status', 'created_at'], unique=False)
    op.create_index(op.f('ix_notification_deliveries_user_id'), 'notification_deliveries', ['user_id'], unique=False)
    op.create_table('practice_records',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('topic', sa.String(length=100), nullable=True),
    sa.Column('skill_id', sa.UUID(), nullable=True),
    sa.Column('difficulty', sa.String(length=6), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('time_spent_minutes', sa.Integer(), nullable=True),
    sa.Column('url', sa.String(length=2000), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('mistakes', sa.Text(), nullable=True),
    sa.Column('practiced_on', sa.Date(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("difficulty IN ('easy','medium','hard')", name=op.f('ck_practice_records_difficulty')),
    sa.CheckConstraint("status IN ('todo','attempted','solved','review')", name=op.f('ck_practice_records_status')),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], name=op.f('fk_practice_records_skill_id_skills'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_practice_records_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_practice_records'))
    )
    op.create_index('ix_practice_records_user_date', 'practice_records', ['user_id', 'practiced_on'], unique=False)
    op.create_table('question_practice_logs',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('question_id', sa.UUID(), nullable=False),
    sa.Column('confidence', sa.Integer(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['question_id'], ['interview_questions.id'], name=op.f('fk_question_practice_logs_question_id_interview_questions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_question_practice_logs_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_question_practice_logs'))
    )
    op.create_index(op.f('ix_question_practice_logs_question_id'), 'question_practice_logs', ['question_id'], unique=False)
    op.create_table('resumes',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('version', sa.String(length=40), nullable=False),
    sa.Column('target_role', sa.String(length=200), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('document_id', sa.UUID(), nullable=True),
    sa.Column('is_primary', sa.Boolean(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_resumes_document_id_documents'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_resumes_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_resumes'))
    )
    # Phase 1 expenses -> transactions (data preserved)
    op.drop_index(op.f('ix_expenses_user_spent_on'), table_name='expenses')
    op.rename_table('expenses', 'transactions')
    op.execute("ALTER TABLE transactions RENAME CONSTRAINT pk_expenses TO pk_transactions")
    op.execute("ALTER TABLE transactions RENAME CONSTRAINT fk_expenses_user_id_users TO fk_transactions_user_id_users")
    op.execute("ALTER TABLE transactions RENAME CONSTRAINT ck_expenses_amount_positive TO ck_transactions_amount_positive")
    op.add_column('transactions', sa.Column('kind', sa.String(length=7), server_default='expense', nullable=False))
    op.add_column('transactions', sa.Column('payment_method', sa.String(length=40), nullable=True))
    op.add_column('transactions', sa.Column('notes', sa.Text(), nullable=True))
    op.add_column('transactions', sa.Column('subscription_id', sa.UUID(), nullable=True))
    op.create_check_constraint(op.f('ck_transactions_kind'), 'transactions', "kind IN ('expense','income')")
    op.create_foreign_key(op.f('fk_transactions_subscription_id_subscriptions'), 'transactions', 'subscriptions', ['subscription_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_transactions_user_spent_on', 'transactions', ['user_id', 'spent_on'], unique=False)
    op.create_index('uq_transactions_subscription_date', 'transactions', ['subscription_id', 'spent_on'], unique=True, postgresql_where=sa.text('subscription_id IS NOT NULL'))
    op.create_table('events',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('location', sa.String(length=300), nullable=True),
    sa.Column('color', sa.String(length=20), nullable=True),
    sa.Column('all_day', sa.Boolean(), nullable=False),
    sa.Column('start_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('end_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('start_date', sa.Date(), nullable=True),
    sa.Column('end_date', sa.Date(), nullable=True),
    sa.Column('timezone', sa.String(length=64), nullable=False),
    sa.Column('recurrence', sa.JSON(), nullable=True),
    sa.Column('excluded_dates', sa.JSON(), nullable=False),
    sa.Column('reminder_minutes', sa.Integer(), nullable=True),
    sa.Column('task_id', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('(all_day AND start_date IS NOT NULL AND end_date IS NOT NULL AND end_date >= start_date) OR (NOT all_day AND start_at IS NOT NULL AND end_at IS NOT NULL AND end_at >= start_at)', name=op.f('ck_events_time_shape')),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], name=op.f('fk_events_task_id_tasks'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_events_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_events'))
    )
    op.create_index(op.f('ix_events_task_id'), 'events', ['task_id'], unique=False)
    op.create_index('ix_events_user_start', 'events', ['user_id', 'start_at'], unique=False)
    op.create_index('ix_events_user_start_date', 'events', ['user_id', 'start_date'], unique=False)
    op.create_table('focus_sessions',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('task_id', sa.UUID(), nullable=True),
    sa.Column('kind', sa.String(length=12), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('planned_minutes', sa.Integer(), nullable=False),
    sa.Column('duration_seconds', sa.Integer(), nullable=False),
    sa.Column('completed', sa.Boolean(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('focus','short_break','long_break')", name=op.f('ck_focus_sessions_kind')),
    sa.CheckConstraint('duration_seconds >= 0', name=op.f('ck_focus_sessions_duration_nonneg')),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], name=op.f('fk_focus_sessions_task_id_tasks'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_focus_sessions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_focus_sessions'))
    )
    op.create_index('ix_focus_sessions_user_started', 'focus_sessions', ['user_id', 'started_at'], unique=False)
    op.create_table('job_applications',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('company', sa.String(length=200), nullable=False),
    sa.Column('role', sa.String(length=200), nullable=False),
    sa.Column('location', sa.String(length=200), nullable=True),
    sa.Column('job_url', sa.String(length=2000), nullable=True),
    sa.Column('source', sa.String(length=100), nullable=True),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('applied_on', sa.Date(), nullable=True),
    sa.Column('follow_up_on', sa.Date(), nullable=True),
    sa.Column('salary', sa.String(length=100), nullable=True),
    sa.Column('resume_id', sa.UUID(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('wishlist','applied','screening','interviewing','offer','accepted','rejected','withdrawn')", name=op.f('ck_job_applications_status')),
    sa.ForeignKeyConstraint(['resume_id'], ['resumes.id'], name=op.f('fk_job_applications_resume_id_resumes'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_job_applications_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_job_applications'))
    )
    op.create_index('ix_job_applications_user_status', 'job_applications', ['user_id', 'status'], unique=False)
    op.create_table('study_plans',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('goal_id', sa.UUID(), nullable=True),
    sa.Column('skill_id', sa.UUID(), nullable=True),
    sa.Column('start_date', sa.Date(), nullable=True),
    sa.Column('end_date', sa.Date(), nullable=True),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active','completed','archived')", name=op.f('ck_study_plans_status')),
    sa.ForeignKeyConstraint(['goal_id'], ['learning_goals.id'], name=op.f('fk_study_plans_goal_id_learning_goals'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], name=op.f('fk_study_plans_skill_id_skills'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_study_plans_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_study_plans'))
    )
    op.create_table('interviews',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('application_id', sa.UUID(), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('round', sa.String(length=100), nullable=False),
    sa.Column('location', sa.String(length=300), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('outcome', sa.String(length=10), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("outcome IN ('pending','passed','failed','cancelled')", name=op.f('ck_interviews_outcome')),
    sa.ForeignKeyConstraint(['application_id'], ['job_applications.id'], name=op.f('fk_interviews_application_id_job_applications'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_interviews_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_interviews'))
    )
    op.create_index(op.f('ix_interviews_application_id'), 'interviews', ['application_id'], unique=False)
    op.create_index('ix_interviews_user_scheduled', 'interviews', ['user_id', 'scheduled_at'], unique=False)
    op.create_table('study_sessions',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('plan_id', sa.UUID(), nullable=True),
    sa.Column('skill_id', sa.UUID(), nullable=True),
    sa.Column('goal_id', sa.UUID(), nullable=True),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('duration_minutes', sa.Integer(), nullable=False),
    sa.Column('actual_minutes', sa.Integer(), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('is_revision', sa.Boolean(), nullable=False),
    sa.Column('revision_of_id', sa.UUID(), nullable=True),
    sa.Column('revision_step', sa.Integer(), nullable=True),
    sa.Column('reminder_notified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['goal_id'], ['learning_goals.id'], name=op.f('fk_study_sessions_goal_id_learning_goals'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['plan_id'], ['study_plans.id'], name=op.f('fk_study_sessions_plan_id_study_plans'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['revision_of_id'], ['study_sessions.id'], name=op.f('fk_study_sessions_revision_of_id_study_sessions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], name=op.f('fk_study_sessions_skill_id_skills'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_study_sessions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_study_sessions'))
    )
    op.create_index('ix_study_sessions_user_completed', 'study_sessions', ['user_id', 'completed_at'], unique=False)
    op.create_index('ix_study_sessions_user_scheduled', 'study_sessions', ['user_id', 'scheduled_at'], unique=False)
    op.create_index('uq_study_sessions_revision', 'study_sessions', ['revision_of_id', 'revision_step'], unique=True)
    op.add_column('notes', sa.Column('is_favorite', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('notes', sa.Column('is_archived', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('notes', sa.Column('folder', sa.String(length=100), nullable=True))
    op.add_column('notes', sa.Column('tags', sa.JSON(), server_default=sa.text("'[]'"), nullable=False))
    op.add_column('notes', sa.Column('status', sa.String(length=12), nullable=True))
    op.add_column('notes', sa.Column('priority', sa.String(length=6), nullable=True))
    op.add_column('notes', sa.Column('category', sa.String(length=60), nullable=True))
    op.add_column('notes', sa.Column('converted_task_id', sa.UUID(), nullable=True))
    op.add_column('notes', sa.Column('converted_project_id', sa.UUID(), nullable=True))
    op.create_foreign_key(op.f('fk_notes_converted_project_id_projects'), 'notes', 'projects', ['converted_project_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key(op.f('fk_notes_converted_task_id_tasks'), 'notes', 'tasks', ['converted_task_id'], ['id'], ondelete='SET NULL')
    op.add_column('notifications', sa.Column('dedupe_key', sa.String(length=200), nullable=True))
    op.create_index('uq_notifications_user_dedupe', 'notifications', ['user_id', 'dedupe_key'], unique=True)
    op.add_column('tasks', sa.Column('status', sa.String(length=12), server_default='not_started', nullable=False))
    op.execute("UPDATE tasks SET status = 'completed' WHERE completed_at IS NOT NULL")
    op.create_check_constraint(op.f('ck_tasks_status'), 'tasks', "status IN ('not_started','in_progress','completed','archived')")
    op.add_column('tasks', sa.Column('category', sa.String(length=60), nullable=True))
    op.add_column('tasks', sa.Column('tags', sa.JSON(), server_default=sa.text("'[]'"), nullable=False))
    op.add_column('tasks', sa.Column('project_id', sa.UUID(), nullable=True))
    op.add_column('tasks', sa.Column('due_time', sa.Time(), nullable=True))
    op.add_column('tasks', sa.Column('remind_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('tasks', sa.Column('reminder_notified_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('tasks', sa.Column('recurrence', sa.JSON(), nullable=True))
    op.add_column('tasks', sa.Column('series_id', sa.UUID(), nullable=True))
    op.create_index(op.f('ix_tasks_project_id'), 'tasks', ['project_id'], unique=False)
    op.create_index('ix_tasks_remind_pending', 'tasks', ['remind_at'], unique=False, postgresql_where=sa.text('reminder_notified_at IS NULL'))
    op.create_index('ix_tasks_user_status', 'tasks', ['user_id', 'status'], unique=False)
    op.create_index('uq_tasks_series_due', 'tasks', ['series_id', 'due_date'], unique=True, postgresql_where=sa.text('series_id IS NOT NULL'))
    op.create_foreign_key(op.f('fk_tasks_project_id_projects'), 'tasks', 'projects', ['project_id'], ['id'], ondelete='SET NULL')
    op.add_column('user_settings', sa.Column('notify_tasks', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('user_settings', sa.Column('notify_events', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('user_settings', sa.Column('notify_deadlines', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('user_settings', sa.Column('notify_subscriptions', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('user_settings', sa.Column('notify_budget', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('user_settings', sa.Column('notify_study', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('user_settings', sa.Column('notify_career', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('user_settings', sa.Column('notify_automations', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('user_settings', sa.Column('briefing_daily_enabled', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('user_settings', sa.Column('briefing_time', sa.String(length=5), server_default='08:00', nullable=False))
    op.add_column('user_settings', sa.Column('weekly_review_enabled', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('user_settings', sa.Column('weekly_review_day', sa.Integer(), server_default='6', nullable=False))


def downgrade() -> None:
    op.drop_column('user_settings', 'weekly_review_day')
    op.drop_column('user_settings', 'weekly_review_enabled')
    op.drop_column('user_settings', 'briefing_time')
    op.drop_column('user_settings', 'briefing_daily_enabled')
    op.drop_column('user_settings', 'notify_automations')
    op.drop_column('user_settings', 'notify_career')
    op.drop_column('user_settings', 'notify_study')
    op.drop_column('user_settings', 'notify_budget')
    op.drop_column('user_settings', 'notify_subscriptions')
    op.drop_column('user_settings', 'notify_deadlines')
    op.drop_column('user_settings', 'notify_events')
    op.drop_column('user_settings', 'notify_tasks')
    op.drop_constraint(op.f('fk_tasks_project_id_projects'), 'tasks', type_='foreignkey')
    op.drop_index('uq_tasks_series_due', table_name='tasks', postgresql_where=sa.text('series_id IS NOT NULL'))
    op.drop_index('ix_tasks_user_status', table_name='tasks')
    op.drop_index('ix_tasks_remind_pending', table_name='tasks', postgresql_where=sa.text('reminder_notified_at IS NULL'))
    op.drop_index(op.f('ix_tasks_project_id'), table_name='tasks')
    op.drop_column('tasks', 'series_id')
    op.drop_column('tasks', 'recurrence')
    op.drop_column('tasks', 'reminder_notified_at')
    op.drop_column('tasks', 'remind_at')
    op.drop_column('tasks', 'due_time')
    op.drop_column('tasks', 'project_id')
    op.drop_column('tasks', 'tags')
    op.drop_column('tasks', 'category')
    op.drop_constraint(op.f('ck_tasks_status'), 'tasks', type_='check')
    op.drop_column('tasks', 'status')
    op.drop_index('uq_notifications_user_dedupe', table_name='notifications')
    op.drop_column('notifications', 'dedupe_key')
    op.drop_constraint(op.f('fk_notes_converted_task_id_tasks'), 'notes', type_='foreignkey')
    op.drop_constraint(op.f('fk_notes_converted_project_id_projects'), 'notes', type_='foreignkey')
    op.drop_column('notes', 'converted_project_id')
    op.drop_column('notes', 'converted_task_id')
    op.drop_column('notes', 'category')
    op.drop_column('notes', 'priority')
    op.drop_column('notes', 'status')
    op.drop_column('notes', 'tags')
    op.drop_column('notes', 'folder')
    op.drop_column('notes', 'is_archived')
    op.drop_column('notes', 'is_favorite')
    op.drop_index('uq_study_sessions_revision', table_name='study_sessions')
    op.drop_index('ix_study_sessions_user_scheduled', table_name='study_sessions')
    op.drop_index('ix_study_sessions_user_completed', table_name='study_sessions')
    op.drop_table('study_sessions')
    op.drop_index('ix_interviews_user_scheduled', table_name='interviews')
    op.drop_index(op.f('ix_interviews_application_id'), table_name='interviews')
    op.drop_table('interviews')
    op.drop_table('study_plans')
    op.drop_index('ix_job_applications_user_status', table_name='job_applications')
    op.drop_table('job_applications')
    op.drop_index('ix_focus_sessions_user_started', table_name='focus_sessions')
    op.drop_table('focus_sessions')
    op.drop_index('ix_events_user_start_date', table_name='events')
    op.drop_index('ix_events_user_start', table_name='events')
    op.drop_index(op.f('ix_events_task_id'), table_name='events')
    op.drop_table('events')
    op.drop_index('uq_transactions_subscription_date', table_name='transactions', postgresql_where=sa.text('subscription_id IS NOT NULL'))
    op.drop_index('ix_transactions_user_spent_on', table_name='transactions')
    # Income rows have no Phase 1 equivalent.
    op.execute("DELETE FROM transactions WHERE kind = 'income'")
    op.drop_constraint(op.f('fk_transactions_subscription_id_subscriptions'), 'transactions', type_='foreignkey')
    op.drop_constraint(op.f('ck_transactions_kind'), 'transactions', type_='check')
    for col in ('subscription_id', 'notes', 'payment_method', 'kind'):
        op.drop_column('transactions', col)
    op.rename_table('transactions', 'expenses')
    op.execute("ALTER TABLE expenses RENAME CONSTRAINT pk_transactions TO pk_expenses")
    op.execute("ALTER TABLE expenses RENAME CONSTRAINT fk_transactions_user_id_users TO fk_expenses_user_id_users")
    op.execute("ALTER TABLE expenses RENAME CONSTRAINT ck_transactions_amount_positive TO ck_expenses_amount_positive")
    op.create_index(op.f('ix_expenses_user_spent_on'), 'expenses', ['user_id', 'spent_on'], unique=False)
    op.drop_table('resumes')
    op.drop_index(op.f('ix_question_practice_logs_question_id'), table_name='question_practice_logs')
    op.drop_table('question_practice_logs')
    op.drop_index('ix_practice_records_user_date', table_name='practice_records')
    op.drop_table('practice_records')
    op.drop_index(op.f('ix_notification_deliveries_user_id'), table_name='notification_deliveries')
    op.drop_index('ix_notification_deliveries_status', table_name='notification_deliveries')
    op.drop_index(op.f('ix_notification_deliveries_notification_id'), table_name='notification_deliveries')
    op.drop_table('notification_deliveries')
    op.drop_table('learning_goals')
    op.drop_table('document_texts')
    op.drop_index('uq_automation_runs_key', table_name='automation_runs')
    op.drop_table('automation_runs')
    op.drop_index('ix_ai_messages_conversation_created', table_name='ai_messages')
    op.drop_table('ai_messages')
    op.drop_index('ix_subscriptions_user_next', table_name='subscriptions')
    op.drop_table('subscriptions')
    op.drop_table('skills')
    op.drop_table('restore_jobs')
    op.drop_index('ix_projects_user_status', table_name='projects')
    op.drop_table('projects')
    op.drop_index('ix_knowledge_chunks_user', table_name='knowledge_chunks')
    op.drop_index('ix_knowledge_chunks_tsv', table_name='knowledge_chunks', postgresql_using='gin')
    op.drop_index('ix_knowledge_chunks_source', table_name='knowledge_chunks')
    op.drop_table('knowledge_chunks')
    op.drop_table('interview_questions')
    op.drop_index('uq_finance_categories_user_kind_name', table_name='finance_categories')
    op.drop_table('finance_categories')
    op.drop_index('ix_documents_user_created', table_name='documents')
    op.drop_table('documents')
    op.drop_index('uq_budgets_user_month_category', table_name='budgets')
    op.drop_table('budgets')
    op.drop_index('uq_briefing_dismissals', table_name='briefing_dismissals')
    op.drop_table('briefing_dismissals')
    op.drop_index('ix_bookmarks_user_created', table_name='bookmarks')
    op.drop_table('bookmarks')
    op.drop_index('ix_automations_due', table_name='automations')
    op.drop_table('automations')
    op.drop_index('ix_ai_conversations_user_updated', table_name='ai_conversations')
    op.drop_table('ai_conversations')
