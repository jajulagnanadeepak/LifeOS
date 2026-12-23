"""In-process background scheduler.

Runs every job once per tick inside the API process: no extra infrastructure is needed for a
personal deployment. A Postgres advisory lock makes sure only one process runs a tick when
several API workers are started; every job is idempotent anyway (dedupe keys, unique indexes,
per-row markers), so a crash mid-tick is safe to repeat.
"""

import asyncio
import contextlib
from collections.abc import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import SessionLocal

log = get_logger(__name__)
LOCK_ID = 727_001  # arbitrary, unique to LifeOS

Job = Callable[[Session], int]


def jobs() -> list[tuple[str, Job]]:
    from app.services import automation_service, finance_service, learning_service, task_service
    from app.services.briefing_service import scan_briefings
    from app.services.documents_service import process_pending_documents
    from app.services.knowledge_service import embed_pending_chunks, index_unindexed_notes
    from app.services.notifications import send_pending_emails
    from app.services.reminder_scanner import (
        scan_deadlines,
        scan_due_reminders,
        scan_event_reminders,
        scan_task_reminders,
    )

    return [
        ("reminders", scan_due_reminders),
        ("task_reminders", scan_task_reminders),
        ("deadlines", scan_deadlines),
        ("event_reminders", scan_event_reminders),
        ("recurring_tasks", task_service.roll_recurring_tasks),
        ("study_reminders", learning_service.scan_study_reminders),
        ("career_reminders", learning_service.scan_career_reminders),
        ("subscriptions", finance_service.scan_subscriptions),
        ("briefings", scan_briefings),
        ("automations", automation_service.run_due_automations),
        ("documents", process_pending_documents),
        ("note_index", index_unindexed_notes),
        ("embeddings", embed_pending_chunks),
        ("emails", send_pending_emails),
    ]


def run_tick(db: Session) -> dict[str, int]:
    """Runs every job once. Returns {job: items handled}; failures are logged and skipped."""
    results: dict[str, int] = {}
    for name, job in jobs():
        try:
            results[name] = job(db)
        except Exception:
            db.rollback()
            log.exception("scheduler_job_failed", job=name)
            results[name] = -1
    return results


def _locked_tick() -> dict[str, int] | None:
    with SessionLocal() as db:
        got = db.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID})
        if not got:
            return None
        try:
            return run_tick(db)
        finally:
            db.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            db.commit()


async def run_scheduler(stop: asyncio.Event) -> None:
    interval = get_settings().reminder_scan_interval_seconds
    while not stop.is_set():
        try:
            results = await asyncio.to_thread(_locked_tick)
            if results and any(v for v in results.values()):
                log.info("scheduler_tick", **{k: v for k, v in results.items() if v})
        except Exception:
            log.exception("scheduler_tick_failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval)
