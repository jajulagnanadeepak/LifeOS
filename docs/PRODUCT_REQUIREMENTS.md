# Product requirements (Phase 2)

## Vision

A private, calm everyday workspace that answers four questions: *What should I do today? What's coming next?
What did I save? How can LifeOS help right now?* It should feel like one product, not a bundle of apps.

## Users and principles

Individuals managing work, study, career and personal life. Principles:

1. Real data only: no fabricated metrics, mock AI answers or fake confirmations.
2. Optional integrations degrade gracefully (AI, email, OCR) and say so honestly.
3. Nothing consequential happens without confirmation (AI actions, restores, deletions).
4. Private by default: strict per-user isolation, AI sees personal data only with consent.
5. Simple navigation; progressive disclosure for advanced options.
6. Mobile-first responsive layouts with Quick Add always one tap away.

## Scope

The full requirement list (sections 1-24 of the Phase 2 brief) is mapped feature-by-feature in
[FEATURE_MATRIX.md](FEATURE_MATRIX.md). Summary by module:

| Module | Must have |
| --- | --- |
| Productivity | Rich tasks, My Day, Upcoming, projects, recurrence without duplicates, reminders, focus mode |
| Calendar | Day/week/month/agenda, recurrence, reminders, task links, DST-correct |
| Knowledge vault | Markdown notes, ideas with conversion, bookmarks, secure documents with extraction and search |
| AI assistant | Optional Groq (default) via abstraction, general/personal/document modes, RAG with citations, confirmed actions, history, streaming |
| Learning & career | Skills, goals, plans, sessions with revisions, practice, applications, interviews, question bank |
| Finance | Income/expense, categories, budgets with alerts, subscriptions, reports, per-user currency |
| Tools | Real document, text, developer and productivity utilities; no code execution |
| Quick capture | One action for 7 record types; AI interpretation with review |
| Search | Universal, grouped, keyboard-driven, FTS + semantic, owner-scoped |
| Briefing | Daily briefing and weekly review from real records; optional automatic delivery |
| Notifications | Central service, preferences, dedupe, email delivery tracking |
| Automations | Trigger → action, idempotent, history, templates, AI drafts with review |
| Data | CSV/JSON/ZIP export, validated staged restore, account deletion |

## Out of scope

Bank connections, submitting job applications externally, autonomous agents, multi-user sharing, native mobile
apps, paid cloud provisioning.

## Success criteria

The acceptance criteria in section 24 of the brief; current verification status is in
[TESTING_REPORT.md](TESTING_REPORT.md).
