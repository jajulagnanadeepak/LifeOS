# API documentation

Base path: `/api/v1`. Interactive docs (Swagger UI) are served at `/api/docs` and the OpenAPI schema at
`/api/openapi.json` when `ENVIRONMENT` is not `production`.

**123 paths / 191 operations.** The tables below are generated from the OpenAPI schema of the running code.

## Conventions

- **Auth:** `Authorization: Bearer <access token>` (15 min). The refresh token is an httpOnly, `SameSite=Strict`
  cookie scoped to `/api/v1/auth`; `POST /auth/refresh` rotates it (reuse of an old token revokes the session family).
- **Ownership:** every record endpoint is scoped to the authenticated user. Another user's id returns `404`, and
  foreign keys in request bodies (project, skill, document, task…) are checked for ownership (`400` if not yours).
- **Errors:** `{"error": {"code": "...", "message": "...", "details": ...}}`. Codes include `validation_error` (422),
  `not_found` (404), `conflict` (409), `unauthorized` (401), `forbidden` (403), `rate_limited` (429),
  `file_too_large` / `storage_quota_exceeded` (413), `ai_not_configured` (503), `ai_rate_limited` (429),
  `ai_timeout` (504), `ai_provider_error` (502), `invalid_backup` (400).
- **Pagination:** `limit` (1-100, generic collections up to 200) and `offset`; responses are
  `{"items": [...], "total": n, "limit": l, "offset": o}`. A few small collections return plain arrays
  (projects, plans, automations, conversations).
- **Dates:** date-times are ISO 8601 and must include an offset; calendar dates are `YYYY-MM-DD`; money is a
  decimal string. "Today" is always computed in the user's time zone.
- **Rate limits (per process):** login 10/min, register 10/h, password reset 5/15 min, uploads 60/min,
  tools 30/min, AI `AI_REQUESTS_PER_MINUTE` per user (default 20).
- **Streaming:** `POST /ai/conversations/{id}/messages` with `"stream": true` returns `text/event-stream` with
  `data: {"type": "delta", "text": ...}` events, then `{"type": "done", "message": {...}}` or
  `{"type": "error", "code", "message"}`.
- **Files:** uploads are `multipart/form-data` (`file`, optional `folder`, comma-separated `tags`). Downloads
  (`/documents/{id}/download`) require auth, are streamed, and are `attachment` unless `inline=true` for safe types.

## Endpoints

### Health

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/health` | Health |
| GET | `/api/v1/health/ready` | Readiness |

### Auth

| Method | Path | Summary |
| --- | --- | --- |
| POST | `/api/v1/auth/register` | Register |
| POST | `/api/v1/auth/login` | Login |
| POST | `/api/v1/auth/refresh` | Refresh |
| POST | `/api/v1/auth/logout` | Logout |
| POST | `/api/v1/auth/change-password` | Change Password |
| POST | `/api/v1/auth/password-reset/request` | Request Reset |
| POST | `/api/v1/auth/password-reset/confirm` | Confirm Reset |
| GET | `/api/v1/auth/sessions` | List Sessions |
| DELETE | `/api/v1/auth/sessions/{session_id}` | Revoke Session |

### Users

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/users/me` | Me |
| DELETE | `/api/v1/users/me` | Delete Account |
| PATCH | `/api/v1/users/me` | Update Me |
| GET | `/api/v1/users/me/preferences` | Get Preferences |
| PATCH | `/api/v1/users/me/preferences` | Update Preferences |
| GET | `/api/v1/users/me/settings` | Get Settings  |
| PATCH | `/api/v1/users/me/settings` | Update Settings |
| GET | `/api/v1/users/me/export` | Export Data |

### Dashboard

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/dashboard/summary` | Summary |

### Tasks

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/tasks` | List Tasks |
| POST | `/api/v1/tasks` | Create Task |
| GET | `/api/v1/tasks/overview` | Overview |
| GET | `/api/v1/tasks/categories` | Categories |
| GET | `/api/v1/tasks/{task_id}` | Get Task |
| PATCH | `/api/v1/tasks/{task_id}` | Update Task |
| DELETE | `/api/v1/tasks/{task_id}` | Delete Task |
| POST | `/api/v1/tasks/{task_id}/duplicate` | Duplicate |

### Projects

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/projects` | List Projects |
| POST | `/api/v1/projects` | Create Project |
| GET | `/api/v1/projects/{project_id}` | Get Project |
| PATCH | `/api/v1/projects/{project_id}` | Update Project |
| DELETE | `/api/v1/projects/{project_id}` | Delete Project |

### Focus

| Method | Path | Summary |
| --- | --- | --- |
| POST | `/api/v1/focus/sessions` | Record Session |
| GET | `/api/v1/focus/sessions` | List Sessions |
| GET | `/api/v1/focus/stats` | Stats |

### Calendar

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/events` | Calendar Range |
| POST | `/api/v1/events` | Create Event |
| GET | `/api/v1/events/upcoming` | Upcoming |
| GET | `/api/v1/events/{event_id}` | Get Event |
| PATCH | `/api/v1/events/{event_id}` | Update Event |
| DELETE | `/api/v1/events/{event_id}` | Delete Event |

### Notes

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/notes` | List Notes |
| POST | `/api/v1/notes` | Create Note |
| GET | `/api/v1/notes/folders` | Folders |
| GET | `/api/v1/notes/tags` | Tags |
| GET | `/api/v1/notes/{note_id}` | Get Note |
| PATCH | `/api/v1/notes/{note_id}` | Update Note |
| DELETE | `/api/v1/notes/{note_id}` | Delete Note |
| POST | `/api/v1/notes/{note_id}/convert` | Convert Idea |

### Bookmarks

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/bookmarks/categories` | Categories |
| GET | `/api/v1/bookmarks` | List bookmarks |
| POST | `/api/v1/bookmarks` | Create a bookmark |
| GET | `/api/v1/bookmarks/{record_id}` | Get a bookmark |
| PATCH | `/api/v1/bookmarks/{record_id}` | Update a bookmark |
| DELETE | `/api/v1/bookmarks/{record_id}` | Delete a bookmark |

### Documents

| Method | Path | Summary |
| --- | --- | --- |
| POST | `/api/v1/documents` | Upload Document |
| GET | `/api/v1/documents` | List Documents |
| GET | `/api/v1/documents/storage` | Storage Usage |
| GET | `/api/v1/documents/folders` | Folders |
| GET | `/api/v1/documents/{document_id}` | Get Document |
| PATCH | `/api/v1/documents/{document_id}` | Update Document |
| DELETE | `/api/v1/documents/{document_id}` | Delete Document |
| GET | `/api/v1/documents/{document_id}/download` | Download |
| GET | `/api/v1/documents/{document_id}/text` | Document Text |
| POST | `/api/v1/documents/{document_id}/reindex` | Reindex |

### Reminders

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/reminders` | List Reminders |
| POST | `/api/v1/reminders` | Create Reminder |
| PATCH | `/api/v1/reminders/{reminder_id}` | Update Reminder |
| DELETE | `/api/v1/reminders/{reminder_id}` | Delete Reminder |

### Expenses (compat)

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/expenses` | List Expenses |
| POST | `/api/v1/expenses` | Create Expense |
| PATCH | `/api/v1/expenses/{expense_id}` | Update Expense |
| DELETE | `/api/v1/expenses/{expense_id}` | Delete Expense |

### Finance

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/finance/transactions` | List Transactions |
| POST | `/api/v1/finance/transactions` | Create Transaction |
| PATCH | `/api/v1/finance/transactions/{tx_id}` | Update Transaction |
| DELETE | `/api/v1/finance/transactions/{tx_id}` | Delete Transaction |
| GET | `/api/v1/finance/categories` | Categories |
| POST | `/api/v1/finance/categories` | Create Category |
| DELETE | `/api/v1/finance/categories/{category_id}` | Delete Category |
| GET | `/api/v1/finance/budgets` | List Budgets |
| POST | `/api/v1/finance/budgets` | Create Budget |
| GET | `/api/v1/finance/budgets/status` | Budgets Status |
| PATCH | `/api/v1/finance/budgets/{budget_id}` | Update Budget |
| DELETE | `/api/v1/finance/budgets/{budget_id}` | Delete Budget |
| POST | `/api/v1/finance/subscriptions/{sub_id}/mark-paid` | Mark Paid |
| GET | `/api/v1/finance/summary` | Summary |
| GET | `/api/v1/finance/reports/monthly` | Monthly |
| GET | `/api/v1/finance/reports/categories` | By Category |
| GET | `/api/v1/finance/subscriptions` | List subscriptions |
| POST | `/api/v1/finance/subscriptions` | Create a subscription |
| GET | `/api/v1/finance/subscriptions/{record_id}` | Get a subscription |
| PATCH | `/api/v1/finance/subscriptions/{record_id}` | Update a subscription |
| DELETE | `/api/v1/finance/subscriptions/{record_id}` | Delete a subscription |

### Learning

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/learning/overview` | Overview |
| POST | `/api/v1/learning/sessions/{session_id}/complete` | Complete |
| GET | `/api/v1/learning/plans` | List Plans |
| POST | `/api/v1/learning/plans` | Create Plan |
| PATCH | `/api/v1/learning/plans/{plan_id}` | Update Plan |
| DELETE | `/api/v1/learning/plans/{plan_id}` | Delete Plan |
| GET | `/api/v1/learning/skills` | List skills |
| POST | `/api/v1/learning/skills` | Create a skill |
| GET | `/api/v1/learning/skills/{record_id}` | Get a skill |
| PATCH | `/api/v1/learning/skills/{record_id}` | Update a skill |
| DELETE | `/api/v1/learning/skills/{record_id}` | Delete a skill |
| GET | `/api/v1/learning/goals` | List goals |
| POST | `/api/v1/learning/goals` | Create a goal |
| GET | `/api/v1/learning/goals/{record_id}` | Get a goal |
| PATCH | `/api/v1/learning/goals/{record_id}` | Update a goal |
| DELETE | `/api/v1/learning/goals/{record_id}` | Delete a goal |
| GET | `/api/v1/learning/sessions` | List study sessions |
| POST | `/api/v1/learning/sessions` | Create a study session |
| GET | `/api/v1/learning/sessions/{record_id}` | Get a study session |
| PATCH | `/api/v1/learning/sessions/{record_id}` | Update a study session |
| DELETE | `/api/v1/learning/sessions/{record_id}` | Delete a study session |
| GET | `/api/v1/learning/practice` | List practice records |
| POST | `/api/v1/learning/practice` | Create a practice record |
| GET | `/api/v1/learning/practice/{record_id}` | Get a practice record |
| PATCH | `/api/v1/learning/practice/{record_id}` | Update a practice record |
| DELETE | `/api/v1/learning/practice/{record_id}` | Delete a practice record |

### Career

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/career/overview` | Overview |
| POST | `/api/v1/career/questions/{question_id}/practice` | Practice Question |
| GET | `/api/v1/career/questions/{question_id}/practice` | Practice History |
| GET | `/api/v1/career/resumes` | List resumes |
| POST | `/api/v1/career/resumes` | Create a resume |
| GET | `/api/v1/career/resumes/{record_id}` | Get a resume |
| PATCH | `/api/v1/career/resumes/{record_id}` | Update a resume |
| DELETE | `/api/v1/career/resumes/{record_id}` | Delete a resume |
| GET | `/api/v1/career/applications` | List applications |
| POST | `/api/v1/career/applications` | Create a application |
| GET | `/api/v1/career/applications/{record_id}` | Get a application |
| PATCH | `/api/v1/career/applications/{record_id}` | Update a application |
| DELETE | `/api/v1/career/applications/{record_id}` | Delete a application |
| GET | `/api/v1/career/interviews` | List interviews |
| POST | `/api/v1/career/interviews` | Create a interview |
| GET | `/api/v1/career/interviews/{record_id}` | Get a interview |
| PATCH | `/api/v1/career/interviews/{record_id}` | Update a interview |
| DELETE | `/api/v1/career/interviews/{record_id}` | Delete a interview |
| GET | `/api/v1/career/questions` | List questions |
| POST | `/api/v1/career/questions` | Create a question |
| GET | `/api/v1/career/questions/{record_id}` | Get a question |
| PATCH | `/api/v1/career/questions/{record_id}` | Update a question |
| DELETE | `/api/v1/career/questions/{record_id}` | Delete a question |

### Ai

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/ai/status` | Ai Status: `provider` (groq), `model`, `configured`, `tools`, `semantic_search`, `personal_data_allowed`, `indexed_chunks`, `embedded_chunks`. Never includes the key. |
| GET | `/api/v1/ai/usage` | Usage |
| GET | `/api/v1/ai/conversations` | List Conversations |
| POST | `/api/v1/ai/conversations` | Create Conversation |
| PATCH | `/api/v1/ai/conversations/{conversation_id}` | Update Conversation |
| DELETE | `/api/v1/ai/conversations/{conversation_id}` | Delete Conversation |
| GET | `/api/v1/ai/conversations/{conversation_id}/messages` | List Messages |
| POST | `/api/v1/ai/conversations/{conversation_id}/messages` | Send Message |
| POST | `/api/v1/ai/messages/{message_id}/actions/{action_id}` | Decide Action |
| POST | `/api/v1/ai/quick-capture` | Quick Capture |
| POST | `/api/v1/ai/documents/{document_id}/assist` | Document Assist |
| POST | `/api/v1/ai/prioritize` | Prioritize |
| POST | `/api/v1/ai/briefing-summary` | Briefing Summary |
| POST | `/api/v1/ai/study-plan` | Study Plan |
| POST | `/api/v1/ai/automation-draft` | Automation Draft |

### Briefing

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/briefing/daily` | Daily |
| POST | `/api/v1/briefing/dismiss` | Dismiss |
| GET | `/api/v1/briefing/weekly` | Weekly |

### Automations

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/automations` | List Automations |
| POST | `/api/v1/automations` | Create Automation |
| GET | `/api/v1/automations/{automation_id}` | Get Automation |
| PATCH | `/api/v1/automations/{automation_id}` | Update Automation |
| DELETE | `/api/v1/automations/{automation_id}` | Delete Automation |
| POST | `/api/v1/automations/{automation_id}/run` | Run Now |
| GET | `/api/v1/automations/{automation_id}/runs` | Runs |

### Notifications

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/notifications` | List Notifications |
| GET | `/api/v1/notifications/unread-count` | Unread Count |
| GET | `/api/v1/notifications/deliveries` | Deliveries |
| GET | `/api/v1/notifications/channels` | Channels |
| POST | `/api/v1/notifications/{notification_id}/read` | Mark Read |
| POST | `/api/v1/notifications/{notification_id}/unread` | Mark Unread |
| POST | `/api/v1/notifications/read-all` | Mark All Read |
| DELETE | `/api/v1/notifications/read` | Delete Read |
| DELETE | `/api/v1/notifications/{notification_id}` | Delete Notification |

### Search

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/search` | Search |

### Data

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/data/export/{dataset}.csv` | Export Csv |
| GET | `/api/v1/data/backup` | Backup |
| POST | `/api/v1/data/restore/preview` | Restore Preview |
| POST | `/api/v1/data/restore/{job_id}/confirm` | Restore Confirm |
| DELETE | `/api/v1/data/restore/{job_id}` | Restore Cancel |

### Tools

| Method | Path | Summary |
| --- | --- | --- |
| POST | `/api/v1/tools/extract-text` | Extract Text |
| POST | `/api/v1/tools/pdf/merge` | Merge Pdfs |
| POST | `/api/v1/tools/pdf/split` | Split Pdf |
| POST | `/api/v1/tools/convert` | Convert |
| GET | `/api/v1/tools/capabilities` | Capabilities |

### System

| Method | Path | Summary |
| --- | --- | --- |
| GET | `/api/v1/system/ai-status` | Ai Status |
| GET | `/api/v1/system/capabilities` | Capabilities |
