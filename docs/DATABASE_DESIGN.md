# Database design

PostgreSQL 16 with the `vector` extension (pgvector). All primary keys are UUIDs; timestamps are `timestamptz`.
Every user-owned table has `user_id → users.id ON DELETE CASCADE`, so deleting an account deletes everything.

## Migrations

| Revision | Contents |
| --- | --- |
| `0001` | Phase 1: users, preferences, settings, refresh/reset tokens, audit log, tasks, notes, reminders, expenses, notifications. |
| `0002` | Phase 2: `CREATE EXTENSION vector`; `expenses` renamed to `transactions` (rows kept, `kind` added); new columns on tasks/notes/notifications/user_settings with safe server defaults and a status backfill; all new tables below. Downgrade reverses the rename (income rows are removed because Phase 1 has no equivalent). |

`alembic check` reports no drift between models and migrations (also run in CI).

## Tables

### Core and auth (Phase 1)
`users`, `user_preferences` (theme, time zone, formats, currency, hidden widgets), `user_settings`
(notification switches per type, briefing schedule, privacy/AI consent), `refresh_tokens` (hashed, family-based
rotation), `password_reset_tokens` (hashed), `audit_logs`.

### Productivity
| Table | Key columns | Notes |
| --- | --- | --- |
| `projects` | name, description, status, deadline, color | progress is computed from tasks |
| `tasks` | title, description, priority, status (`not_started/in_progress/completed/archived`), category, tags (JSON), project_id, due_date, due_time, remind_at, reminder_notified_at, recurrence (JSON), series_id, completed_at | partial unique index `(series_id, due_date)` makes recurrence idempotent; partial index on pending reminders |
| `reminders` | title, notes, remind_at, is_done, notified_at | Phase 1 |
| `focus_sessions` | task_id, kind, started_at, ended_at, planned_minutes, duration_seconds, completed | |
| `events` | title, all_day, start_at/end_at **or** start_date/end_date, timezone, recurrence, excluded_dates, reminder_minutes, task_id | check constraint enforces the timed/all-day shape |

### Knowledge
| Table | Notes |
| --- | --- |
| `notes` | kind `note/idea`, Markdown content, folder, tags, pin/favorite/archive, idea status/priority/category, converted task/project ids |
| `bookmarks` | url, title, description, category, tags, favorite |
| `documents` | title, original filename, extension, content type, size, sha256, `storage_key` (unique, never derived from the file name), folder, tags, page_count, text_status/error/chars, indexed_at |
| `document_texts` | extracted text, 1:1 with documents (kept separate so listing never loads it) |
| `knowledge_chunks` | user_id, source_type (`note/document`), source_id, chunk_index, title, content, location ("page 3"), generated `tsv tsvector` (GIN index), `embedding vector(768)` (nullable), embedded_at |

### AI
`ai_conversations` (title, mode, document_ids), `ai_messages` (role, content, sources JSON, actions JSON with
status `proposed/executed/dismissed`, model, input/output tokens).

### Learning and career
`skills` (levels 0-10, resources JSON), `learning_goals`, `study_plans`, `study_sessions` (revision_of_id +
revision_step unique → idempotent spaced revisions), `practice_records`, `resumes`, `job_applications`,
`interviews`, `interview_questions`, `question_practice_logs`.

### Finance
`transactions` (kind `expense/income`, amount > 0, currency, category, payment_method, spent_on,
subscription_id; unique `(subscription_id, spent_on)` so "mark paid" can't double-log), `finance_categories`
(custom, unique per user/kind/name), `budgets` (month `YYYY-MM` or NULL = every month, category or NULL =
overall; unique on `(user_id, coalesce(month,''), coalesce(category,''))`), `subscriptions`.

### Automation and system
`automations` (trigger/action type + JSON config, enabled, next_run_at), `automation_runs` (unique
`(automation_id, run_key)`), `notifications` (unique `(user_id, dedupe_key)`), `notification_deliveries`
(email status/attempts/error), `briefing_dismissals`, `restore_jobs` (staged restores, 2 h expiry).

## Backup format

`GET /api/v1/data/backup` returns:

```json
{
  "format": "lifeos-backup",
  "version": 2,
  "app": "LifeOS",
  "exported_at": "2026-12-19T04:00:00+00:00",
  "profile": {"id": "...", "email": "...", "full_name": "..."},
  "preferences": {"theme": "dark", "timezone": "Asia/Kolkata", "...": "..."},
  "settings": {"notify_email": false, "...": "..."},
  "data": {
    "projects": [{"id": "uuid", "name": "...", "...": "..."}],
    "tasks": [], "notes": [], "reminders": [], "focus_sessions": [], "events": [], "bookmarks": [],
    "documents": [], "skills": [], "learning_goals": [], "study_plans": [], "study_sessions": [],
    "practice_records": [], "resumes": [], "job_applications": [], "interviews": [],
    "interview_questions": [], "question_practice_logs": [], "finance_categories": [],
    "subscriptions": [], "transactions": [], "budgets": [], "automations": [],
    "ai_conversations": [], "ai_messages": []
  }
}
```

Each row contains every column except `user_id` (UUIDs and dates as strings, money as decimal strings).
`?include_files=true` returns a ZIP with `backup.json` and `files/<document id>`. Not included: passwords and
tokens, audit logs, notifications, automation run history, and derived data (extracted text, search chunks,
embeddings), which are rebuilt after restore. Phase 1 exports (`"format": "lifeos-export"`) can also be restored.

### Restore semantics

1. Upload → parse → every row is type-checked against the table's columns (unknown datasets/fields are reported).
2. A preview lists rows per dataset, how many already exist, and rows owned by another account.
3. The user confirms with `skip_existing` (default) or `import_as_copies`, and optionally restores preferences.
4. One transaction with a savepoint per row: existing rows are never updated; rows that belong to someone else
   always get new ids; foreign keys are remapped; rows whose required parent is missing are skipped and counted.
5. Document files are written from the ZIP to new storage keys (removed again if the transaction fails);
   restored documents are re-extracted and notes re-indexed.

## Database backup (operators)

See `DEPLOYMENT_GUIDE.md#backups`. `pg_dump -Fc` / `pg_restore` round trip was verified (users, tasks,
`vector` extension and migration version restored).
