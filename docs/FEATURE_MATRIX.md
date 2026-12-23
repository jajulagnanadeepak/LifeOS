# Feature matrix

Legend: ✅ implemented and tested · 🟡 implemented, partially verified (see note) · ➖ intentionally out of scope

| # | Requirement area | Feature | Status | Verified by |
| --- | --- | --- | --- | --- |
| 2 | Productivity | Tasks with title, description, due date/time, priority, status (4), category, tags, project, reminder, recurrence, created/completed dates | ✅ | test_tasks_projects, test_recurrence, e2e 1/6 |
| 2 | | My Day (today + overdue, important, completed, progress, quick add) · Upcoming (grouped by day) | ✅ | modules.test, e2e 1 |
| 2 | | Create, edit, delete, complete, reopen, archive, duplicate, search, filter, sort | ✅ | test_tasks_projects |
| 2 | | Recurring daily/weekly(weekdays)/monthly/yearly + interval + end date; no duplicates | ✅ | test_recurrence, e2e 6 |
| 2 | | Projects with description, deadline, status, progress | ✅ | test_tasks_projects |
| 2 | | Reminders: in-app, email (if SMTP), browser (opt-in), preferences | 🟡 | email verified with local SMTP only; browser notifications not automated |
| 2 | | Focus mode: Pomodoro, history, durations, task association/completion, distraction-free screen | ✅ | test_tasks_projects (API); UI manual |
| 3 | Calendar | Day/week/month/agenda, create/edit/delete, all-day, reminders, recurrence, single-occurrence delete, linked tasks, upcoming list, DST-correct | ✅ | test_calendar, modules.test, e2e 3 |
| 4 | Knowledge | Notes: Markdown + preview, autosave, pin, archive, tags, folders, favorites, search | ✅ | test_vault_documents |
| 4 | | Ideas: categories, status, priority, convert to task/project | ✅ | test_vault_documents |
| 4 | | Bookmarks: URL, title, description, category, tags, favorites, search, open | ✅ | test_vault_documents, modules.test |
| 4 | | Documents: PDF/DOCX/TXT/MD/CSV/XLSX/images, validation, upload/download/preview/rename/folders/tags/delete/metadata/search, quota, streaming | ✅ | test_vault_documents, e2e 2 |
| 5 | AI | Provider abstraction (Groq default, Gemini optional), tool calling, optional, clear not-configured state | ✅ | test_ai |
| 5 | | General assistant, history, rename/delete, streaming | 🟡 | fake provider only; no live key |
| 5 | | Personal assistant (schedule, unfinished tasks, notes), create tasks from language (confirmed actions), priorities, weekly review summary | 🟡 | fake provider only |
| 5 | | Document assistant (summary, key points, action items, explain, Q&A) | 🟡 | fake provider only |
| 5 | | RAG: extraction, chunking, embeddings, pgvector, hybrid retrieval, citations, authorised docs only | 🟡 | pipeline tested with a deterministic fake embedder |
| 5 | | Safety: timeouts, retries, rate limits, usage tracking, context limits, injection fencing, no key in frontend | ✅ | test_ai, test_security |
| 6 | Learning | Goals, skills (levels, resources), study plans (incl. AI draft), sessions, revision schedule, practice tracker, history, streak | ✅ | test_learning_finance, e2e 5 |
| 6 | Career | Resumes/versions, applications, statuses, interviews, follow-up reminders, question bank, practice + self-assessment | ✅ | test_learning_finance |
| 7 | Finance | Income/expense CRUD, categories + custom, budgets (overall/category, monthly/one month), utilisation, overspend alerts, subscriptions + renewal reminders + mark paid, reports (monthly, income vs expense, categories, comparisons), currency per user | ✅ | test_learning_finance, e2e 4 |
| 8 | Tools | PDF text extraction, merge, split, OCR, conversion (XLSX→CSV, DOCX/PDF→TXT) | ✅ | backend tools exercised manually + OCR in Docker; UI manual |
| 8 | | Word/char counter, case converter, cleaner, Markdown preview, JSON, Base64, SQL formatter, regex, timestamps, URL codec, UUID, hash, calculator, date diff, countdown, units, checklist, Pomodoro | ✅ | tools.test, modules.test |
| 9 | Quick capture | Task, reminder, note, idea, expense/income, event, bookmark; AI interpretation → editable form → confirm; manual without AI | ✅ | modules.test |
| 10 | Search | Tasks, notes, ideas, documents (content), events, projects, bookmarks, reminders, money, learning, career; FTS + substring; semantic; filters; grouped; recent searches; keyboard; previews; direct navigation | ✅ | test_search_briefing_automation, e2e 2 |
| 11 | Briefing | Daily (calendar, important, overdue, deadlines, reminders, learning, notifications), complete/dismiss, weekly review, AI summary of real data, automatic generation setting | ✅ | test_search_briefing_automation |
| 12 | Notifications | Center, read/unread, mark all, delete, preferences per type, delivery history, dedupe, time zones | ✅ | test_notifications |
| 13 | Automations | Triggers (schedule, due date, subscription, manual), actions (notification, task, reminder, summary), enable/disable/edit/delete, history, idempotent, AI draft with review, templates | ✅ | test_search_briefing_automation, modules.test |
| 14 | Data | CSV exports, JSON/ZIP backup with documented schema, validate → preview → conflicts → confirm → transactional restore → report, DB backup procedure | ✅ | test_backup_restore, e2e 7, pg_dump round trip |
| 15 | UX | Sidebar, bottom nav with Quick Add, responsive (no overflow), dialogs/sheets, skeletons, empty states, confirmations, dark/light, shortcuts | ✅ | e2e responsive, app.test |
| 16 | Home | Greeting, date, progress, priorities, events, quick capture, recent notes/documents, learning, spending, AI entry, customisation | ✅ | app.test, e2e 1/3 |
| 17 | Security | See SECURITY_AND_PRIVACY.md | ✅ | test_security + module isolation tests |
| 20 | Deployment | Docker Compose (dev + prod override), prod build, migrations, health checks, logging, monitoring hook, CI, backup docs | ✅ | Docker stack started and e2e passed against it |
| — | Bank connections, external job applications, autonomous agents, paid cloud deployment | — | ➖ | out of scope by requirement |
