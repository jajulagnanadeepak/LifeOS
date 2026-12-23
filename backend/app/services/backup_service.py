"""Export, backup and restore of a user's data.

Backup format (documented in docs/DATABASE_DESIGN.md#backup-format):
    {"format": "lifeos-backup", "version": 2, "exported_at": ISO, "app": "LifeOS",
     "profile": {...}, "preferences": {...}, "settings": {...},
     "data": {"<dataset>": [ {column: value, ...}, ... ], ...}}
A ZIP backup contains `backup.json` plus `files/<document id>` for every document.

Restore never updates or deletes existing rows: each row is inserted (keeping its id),
skipped when it already exists, or inserted as a copy with a new id. Foreign keys are
remapped through the same id map. Everything runs in one transaction with a savepoint per
row, so a conflicting row is skipped and reported instead of aborting the restore.
"""

import csv
import io
import json
import uuid
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import IO, Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.sql.schema import Column

from app.core.errors import AppError
from app.core.logging import get_logger
from app.models import (
    AIConversation,
    AIMessage,
    Automation,
    Bookmark,
    Budget,
    CalendarEvent,
    Document,
    FinanceCategory,
    FocusSession,
    Interview,
    InterviewQuestion,
    JobApplication,
    LearningGoal,
    Note,
    PracticeRecord,
    Project,
    QuestionPracticeLog,
    Reminder,
    Resume,
    Skill,
    StudyPlan,
    StudySession,
    Subscription,
    Task,
    Transaction,
    User,
)
from app.schemas.user import PreferencesRead, SettingsRead, UserRead
from app.services.storage import get_storage
from app.utils.time import utcnow

log = get_logger(__name__)
FORMAT = "lifeos-backup"
VERSION = 2

# Restore order respects foreign keys.
DATASETS: dict[str, Any] = {
    "projects": Project,
    "tasks": Task,
    "notes": Note,
    "reminders": Reminder,
    "focus_sessions": FocusSession,
    "events": CalendarEvent,
    "bookmarks": Bookmark,
    "documents": Document,
    "skills": Skill,
    "learning_goals": LearningGoal,
    "study_plans": StudyPlan,
    "study_sessions": StudySession,
    "practice_records": PracticeRecord,
    "resumes": Resume,
    "job_applications": JobApplication,
    "interviews": Interview,
    "interview_questions": InterviewQuestion,
    "question_practice_logs": QuestionPracticeLog,
    "finance_categories": FinanceCategory,
    "subscriptions": Subscription,
    "transactions": Transaction,
    "budgets": Budget,
    "automations": Automation,
    "ai_conversations": AIConversation,
    "ai_messages": AIMessage,
}
# dataset -> {column: referenced dataset}
FKS: dict[str, dict[str, str]] = {
    "tasks": {"project_id": "projects", "series_id": "tasks"},
    "notes": {"converted_task_id": "tasks", "converted_project_id": "projects"},
    "focus_sessions": {"task_id": "tasks"},
    "events": {"task_id": "tasks"},
    "learning_goals": {"skill_id": "skills"},
    "study_plans": {"goal_id": "learning_goals", "skill_id": "skills"},
    "study_sessions": {
        "plan_id": "study_plans",
        "skill_id": "skills",
        "goal_id": "learning_goals",
        "revision_of_id": "study_sessions",
    },
    "practice_records": {"skill_id": "skills"},
    "resumes": {"document_id": "documents"},
    "job_applications": {"resume_id": "resumes"},
    "interviews": {"application_id": "job_applications"},
    "question_practice_logs": {"question_id": "interview_questions"},
    "transactions": {"subscription_id": "subscriptions"},
    "ai_messages": {"conversation_id": "ai_conversations"},
}
CSV_DATASETS = {
    "tasks": "tasks",
    "notes": "notes",
    "transactions": "transactions",
    "bookmarks": "bookmarks",
    "events": "events",
    "skills": "skills",
    "study_sessions": "study_sessions",
    "practice": "practice_records",
    "applications": "job_applications",
}
SKIP_COLUMNS = {"user_id"}


def _columns(model: Any) -> list[Column[Any]]:
    return [c for c in model.__table__.columns if c.name not in SKIP_COLUMNS and c.computed is None]


def _to_json(v: Any) -> Any:
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, datetime | date | time):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return v


def _attr(c: Column[Any]) -> str:
    return "metadata_" if c.name == "metadata" else c.key


def serialize(obj: Any) -> dict[str, Any]:
    return {c.name: _to_json(getattr(obj, _attr(c))) for c in _columns(type(obj))}


def build_backup(db: Session, user: User) -> dict[str, Any]:
    data: dict[str, list[dict[str, Any]]] = {}
    for name, model in DATASETS.items():
        rows = db.scalars(select(model).where(model.user_id == user.id)).all()
        data[name] = [serialize(r) for r in rows]
    return {
        "format": FORMAT,
        "version": VERSION,
        "app": "LifeOS",
        "exported_at": utcnow().isoformat(),
        "profile": UserRead.model_validate(user).model_dump(mode="json"),
        "preferences": PreferencesRead.model_validate(user.preferences).model_dump(mode="json"),
        "settings": SettingsRead.model_validate(user.settings).model_dump(mode="json"),
        "data": data,
    }


def write_zip(db: Session, user: User, out: IO[bytes]) -> None:
    backup = build_backup(db, user)
    storage = get_storage()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("backup.json", json.dumps(backup, ensure_ascii=False, indent=1))
        for d in backup["data"]["documents"]:
            key = f"users/{user.id}/documents/{d['id']}"
            row = db.get(Document, uuid.UUID(d["id"]))
            key = row.storage_key if row else key
            if storage.exists(key):
                with storage.open(key) as f, z.open(f"files/{d['id']}", "w") as zf:
                    while chunk := f.read(1024 * 1024):
                        zf.write(chunk)


_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        v = "; ".join(str(x) for x in v)
    elif isinstance(v, dict):
        v = json.dumps(v, ensure_ascii=False)
    s = str(_to_json(v))
    return "'" + s if s.startswith(_FORMULA) else s  # neutralise spreadsheet formulas


def csv_rows(db: Session, user: User, dataset: str) -> Iterator[str]:
    model = DATASETS[CSV_DATASETS[dataset]]
    cols = [c for c in _columns(model) if c.name not in ("embedding",)]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c.name for c in cols])
    yield buf.getvalue()
    buf.seek(0)
    buf.truncate()
    for i, row in enumerate(db.scalars(select(model).where(model.user_id == user.id)).yield_per(500), 1):
        w.writerow([_csv_cell(getattr(row, _attr(c))) for c in cols])
        if i % 500 == 0:  # stream in chunks of 500 rows, not one network write per row
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate()
    if buf.tell():
        yield buf.getvalue()


# ------------------------------------------------------------------ restore
class RestoreValidationError(AppError):
    code = "invalid_backup"


@dataclass
class ParsedBackup:
    meta: dict[str, Any]
    data: dict[str, list[dict[str, Any]]]
    files: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


def _convert(c: Column[Any], v: Any) -> Any:
    if v is None:
        return None
    try:
        py = c.type.python_type
    except NotImplementedError:
        return v
    if py is uuid.UUID:
        return uuid.UUID(str(v))
    if py is datetime:
        dt = datetime.fromisoformat(str(v))
        if dt.tzinfo is None:
            raise ValueError("date-time without timezone")
        return dt
    if py is date:
        return date.fromisoformat(str(v))
    if py is time:
        return time.fromisoformat(str(v))
    if py is Decimal:
        return Decimal(str(v))
    if py is bool:
        if not isinstance(v, bool):
            raise ValueError("expected true/false")
        return v
    if py is int:
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError("expected an integer")
        return v
    if py is str:
        if not isinstance(v, str):
            raise ValueError("expected text")
        if getattr(c.type, "length", None) and len(v) > c.type.length:  # type: ignore[attr-defined]
            raise ValueError(f"longer than {c.type.length} characters")  # type: ignore[attr-defined]
        return v
    if py in (dict, list):
        if not isinstance(v, dict | list):
            raise ValueError("expected JSON")
        return v
    return v


def parse_backup(raw: bytes, filename: str) -> ParsedBackup:
    files: set[str] = set()
    if raw[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                from app.services.documents_service import MAX_ZIP_ENTRIES

                infos = z.infolist()
                # Backups legitimately compress well, so only cap entries and total size
                # (documents are limited by the user's storage quota anyway).
                if len(infos) > MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > 4 * 1024 * 1024 * 1024:
                    raise RestoreValidationError("The ZIP file is too large when expanded")
                names = z.namelist()
                if "backup.json" not in names:
                    raise RestoreValidationError("The ZIP file doesn't contain backup.json")
                text = z.read("backup.json")
                files = {n.removeprefix("files/") for n in names if n.startswith("files/") and n != "files/"}
        except zipfile.BadZipFile:
            raise RestoreValidationError("The ZIP file is damaged") from None
    else:
        text = raw
    try:
        doc = json.loads(text)
    except (ValueError, UnicodeDecodeError):
        raise RestoreValidationError("The file isn't valid JSON") from None
    if not isinstance(doc, dict) or doc.get("format") not in (FORMAT, "lifeos-export"):
        raise RestoreValidationError("This isn't a LifeOS backup file")
    version = doc.get("version")
    warnings: list[str] = []
    if doc.get("format") == "lifeos-export":  # Phase 1 export: datasets at the top level
        data_in: dict[str, Any] = {k: doc.get(k, []) for k in ("tasks", "notes", "reminders")}
        data_in["transactions"] = [{**e, "kind": "expense"} for e in doc.get("expenses", [])]
        warnings.append("This is a Phase 1 export: only tasks, notes, reminders and expenses can be restored.")
    else:
        if not isinstance(version, int) or version > VERSION:
            raise RestoreValidationError("This backup was made by a newer version of LifeOS")
        raw_data = doc.get("data")
        if not isinstance(raw_data, dict):
            raise RestoreValidationError("The backup has no data section")
        data_in = raw_data
    data: dict[str, list[dict[str, Any]]] = {}
    errors: list[str] = []
    for name, rows in data_in.items():
        model = DATASETS.get(name)
        if model is None:
            warnings.append(f"Unknown dataset '{name}' will be ignored")
            continue
        if not isinstance(rows, list):
            errors.append(f"{name}: expected a list")
            continue
        cols = {c.name: c for c in _columns(model)}
        clean_rows = []
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append(f"{name}[{i}]: expected an object")
                continue
            unknown = set(row) - set(cols)
            if unknown and name not in ("tasks", "notes", "transactions"):
                warnings.append(f"{name}: ignoring unknown fields {sorted(unknown)[:5]}")
            clean: dict[str, Any] = {}
            for cname, col in cols.items():
                if cname not in row:
                    continue
                try:
                    clean[cname] = _convert(col, row[cname])
                except (ValueError, TypeError) as exc:
                    errors.append(f"{name}[{i}].{cname}: {exc}")
            if "id" not in clean or clean["id"] is None:
                errors.append(f"{name}[{i}]: missing id")
                continue
            for cname, col in cols.items():
                if (
                    not col.nullable
                    and col.default is None
                    and col.server_default is None
                    and clean.get(cname) is None
                    and cname != "id"
                ):
                    errors.append(f"{name}[{i}]: missing required field {cname}")
            clean_rows.append(clean)
            if len(errors) > 50:
                break
        data[name] = clean_rows
    if errors:
        raise RestoreValidationError("The backup failed validation", details=errors[:50])
    meta = {k: doc.get(k) for k in ("format", "version", "exported_at", "profile", "preferences", "settings")}
    return ParsedBackup(meta=meta, data=data, files=files, warnings=list(dict.fromkeys(warnings))[:20])


def preview(db: Session, user: User, parsed: ParsedBackup) -> dict[str, Any]:
    datasets = []
    for name, rows in parsed.data.items():
        model = DATASETS[name]
        ids = [r["id"] for r in rows]
        existing: set[uuid.UUID] = set()
        foreign: set[uuid.UUID] = set()
        for i in range(0, len(ids), 1000):
            for rid, owner in db.execute(select(model.id, model.user_id).where(model.id.in_(ids[i : i + 1000]))).all():
                (existing if owner == user.id else foreign).add(rid)
        missing_files = sum(
            1 for r in rows if name == "documents" and str(r["id"]) not in parsed.files and r["id"] not in existing
        )
        datasets.append(
            {
                "name": name,
                "rows": len(rows),
                "already_present": len(existing),
                "conflicts_other_account": len(foreign),
                "missing_files": missing_files,
            }
        )
    profile = parsed.meta.get("profile") or {}
    return {
        "format": parsed.meta.get("format"),
        "version": parsed.meta.get("version"),
        "exported_at": parsed.meta.get("exported_at"),
        "source_email": profile.get("email"),
        "same_account": profile.get("id") == str(user.id),
        "datasets": datasets,
        "total_rows": sum(d["rows"] for d in datasets),
        "already_present": sum(d["already_present"] for d in datasets),
        "files_included": len(parsed.files),
        "has_preferences": bool(parsed.meta.get("preferences")),
        "warnings": parsed.warnings,
    }


def restore(
    db: Session, user: User, parsed: ParsedBackup, zip_bytes: bytes | None, *, strategy: str, restore_preferences: bool
) -> dict[str, Any]:
    """Imports inside one transaction. Returns per-dataset counts. Raises on fatal errors
    (after rolling back and removing any files written)."""
    storage = get_storage()
    written: list[str] = []
    id_maps: dict[str, dict[uuid.UUID, uuid.UUID]] = {}
    skip_ids: dict[str, set[uuid.UUID]] = {}
    report: dict[str, dict[str, int]] = {}
    # 1. Decide the target id for every row.
    for name, rows in parsed.data.items():
        model = DATASETS[name]
        ids = [r["id"] for r in rows]
        owners: dict[uuid.UUID, uuid.UUID] = {}
        for i in range(0, len(ids), 1000):
            owners.update(
                dict(db.execute(select(model.id, model.user_id).where(model.id.in_(ids[i : i + 1000]))).all())
            )
        m: dict[uuid.UUID, uuid.UUID] = {}
        skip: set[uuid.UUID] = set()
        for rid in ids:
            owner = owners.get(rid)
            if owner == user.id and strategy == "skip_existing":
                m[rid] = rid
                skip.add(rid)
            elif owner is not None or strategy == "import_as_copies":
                m[rid] = uuid.uuid4()  # never touch a row we don't own
            else:
                m[rid] = rid
        id_maps[name], skip_ids[name] = m, skip

    def owned(model: Any, rid: uuid.UUID) -> bool:
        return db.scalar(select(model.id).where(model.id == rid, model.user_id == user.id)) is not None

    zf = zipfile.ZipFile(io.BytesIO(zip_bytes)) if zip_bytes else None
    try:
        for name in DATASETS:
            ds_rows = parsed.data.get(name)
            if not ds_rows:
                continue
            model = DATASETS[name]
            cols = {c.name: c for c in _columns(model)}
            stats = {"inserted": 0, "skipped_existing": 0, "skipped_invalid": 0}
            for row in ds_rows:
                old_id = row["id"]
                if old_id in skip_ids[name]:
                    stats["skipped_existing"] += 1
                    continue
                values = dict(row)
                values["id"] = id_maps[name][old_id]
                ok = True
                for col, ref in FKS.get(name, {}).items():
                    v = values.get(col)
                    if v is None:
                        continue
                    target = id_maps.get(ref, {}).get(v)
                    if target is None and owned(DATASETS[ref], v):
                        target = v
                    if target is None and col == "series_id":
                        target = None
                    if target is None and not cols[col].nullable:
                        ok = False
                        break
                    values[col] = target
                if not ok:
                    stats["skipped_invalid"] += 1
                    continue
                if name == "ai_conversations":
                    values["document_ids"] = [
                        str(id_maps.get("documents", {}).get(uuid.UUID(d), d)) for d in values.get("document_ids") or []
                    ]
                if name == "documents":
                    src = f"files/{old_id}"
                    if zf is None or src not in zf.namelist():
                        stats["skipped_invalid"] += 1
                        continue
                    key = f"users/{user.id}/documents/{values['id']}"
                    with zf.open(src) as f:
                        storage.save(key, f)  # type: ignore[arg-type]
                    written.append(key)
                    values.update(
                        storage_key=key, text_status="pending", text_error=None, indexed_at=None, text_chars=None
                    )
                if name == "automations":
                    values["next_run_at"] = None
                if name == "tasks":
                    values["reminder_notified_at"] = values.get("reminder_notified_at") or (
                        utcnow() if values.get("remind_at") and values["remind_at"] < utcnow() else None
                    )
                obj = model(user_id=user.id, **{_attr(cols[k]): v for k, v in values.items() if k in cols})
                try:
                    with db.begin_nested():
                        db.add(obj)
                        db.flush()
                    stats["inserted"] += 1
                except IntegrityError:
                    stats["skipped_invalid"] += 1
            report[name] = stats
        # Post-processing: search index for notes, next runs for automations.
        from app.services import automation_service, knowledge_service

        for old in parsed.data.get("notes", []):
            nid = id_maps["notes"][old["id"]]
            if old["id"] not in skip_ids["notes"]:
                n = db.get(Note, nid)
                if n is not None:
                    knowledge_service.index_note(db, n)
        for old in parsed.data.get("automations", []):
            a = db.get(Automation, id_maps["automations"][old["id"]])
            if a is not None and old["id"] not in skip_ids["automations"]:
                automation_service.refresh_next_run(a, user)
        if restore_preferences and parsed.meta.get("preferences"):
            prefs = parsed.meta["preferences"]
            for k in (
                "theme",
                "timezone",
                "date_format",
                "time_format",
                "week_starts_on",
                "default_currency",
                "hidden_dashboard_widgets",
            ):
                if k in prefs:
                    setattr(user.preferences, k, prefs[k])
        db.commit()
    except (SQLAlchemyError, OSError, ValueError) as exc:
        db.rollback()
        for key in written:
            storage.delete(key)
        log.warning("restore_failed", error=type(exc).__name__)
        raise AppError("The restore failed and was rolled back. No data was changed.") from exc
    finally:
        if zf:
            zf.close()
    totals = {k: sum(r[k] for r in report.values()) for k in ("inserted", "skipped_existing", "skipped_invalid")}
    return {
        "datasets": report,
        "totals": totals,
        "preferences_restored": restore_preferences and bool(parsed.meta.get("preferences")),
    }


RESTORE_TTL = timedelta(hours=2)
