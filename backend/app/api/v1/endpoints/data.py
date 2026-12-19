"""Data portability: CSV exports, full backups and a staged, confirmable restore."""

import json
import tempfile
import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.models import RestoreJob
from app.repositories.owned import OwnedRepository
from app.services import audit, backup_service
from app.services.storage import get_storage
from app.utils.time import utcnow

router = APIRouter(prefix="/data", tags=["data"])


def _stamp() -> str:
    return utcnow().strftime("%Y%m%d-%H%M")


CsvDataset = Literal[
    "tasks", "notes", "transactions", "bookmarks", "events", "skills", "study_sessions", "practice", "applications"
]


@router.get("/export/{dataset}.csv")
def export_csv(dataset: CsvDataset, request: Request, db: DbSession, user: CurrentUser) -> StreamingResponse:
    audit.record(db, "data.exported_csv", user_id=user.id, request=request, metadata={"dataset": dataset})
    db.commit()
    return StreamingResponse(
        backup_service.csv_rows(db, user, dataset),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="lifeos-{dataset}-{_stamp()}.csv"'},
    )


@router.get("/backup")
def backup(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    include_files: bool = Query(default=False, description="ZIP with document files"),
) -> StreamingResponse:
    audit.record(db, "data.backup_downloaded", user_id=user.id, request=request, metadata={"files": include_files})
    db.commit()
    if not include_files:
        body = json.dumps(backup_service.build_backup(db, user), ensure_ascii=False, indent=1).encode()
        return StreamingResponse(
            iter([body]),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="lifeos-backup-{_stamp()}.json"'},
        )
    tmp = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)  # noqa: SIM115 - closed by the generator
    backup_service.write_zip(db, user, tmp)
    size = tmp.tell()
    tmp.seek(0)

    def body_iter() -> Iterator[bytes]:
        try:
            while chunk := tmp.read(1024 * 1024):
                yield chunk
        finally:
            tmp.close()

    return StreamingResponse(
        body_iter(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="lifeos-backup-{_stamp()}.zip"',
            "Content-Length": str(size),
        },
    )


class RestorePreview(BaseModel):
    job_id: uuid.UUID
    expires_at: datetime
    preview: dict[str, Any]


class RestoreConfirm(BaseModel):
    strategy: Literal["skip_existing", "import_as_copies"] = "skip_existing"
    restore_preferences: bool = False


def _read_limited(upload: UploadFile, limit: int) -> bytes:
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise AppError(f"Backups can be at most {limit // (1024 * 1024)} MB")
    return data


@router.post("/restore/preview", response_model=RestorePreview)
def restore_preview(
    file: Annotated[UploadFile, File()], request: Request, db: DbSession, user: CurrentUser
) -> RestorePreview:
    """Step 1-4: upload, validate, preview and report conflicts. Nothing is imported yet."""
    raw = _read_limited(file, get_settings().max_restore_mb * 1024 * 1024)
    parsed = backup_service.parse_backup(raw, file.filename or "backup")
    preview = backup_service.preview(db, user, parsed)
    job_id = uuid.uuid4()
    key = f"users/{user.id}/restore/{job_id}"
    import io

    get_storage().save(key, io.BytesIO(raw))
    job = RestoreJob(
        id=job_id,
        user_id=user.id,
        status="staged",
        storage_key=key,
        filename=(file.filename or "backup")[:300],
        preview=preview,
        expires_at=utcnow() + backup_service.RESTORE_TTL,
    )
    db.add(job)
    audit.record(db, "data.restore_staged", user_id=user.id, request=request, metadata={"job_id": str(job_id)})
    db.commit()
    return RestorePreview(job_id=job_id, expires_at=job.expires_at, preview=preview)


@router.post("/restore/{job_id}/confirm")
def restore_confirm(
    job_id: uuid.UUID, data: RestoreConfirm, request: Request, db: DbSession, user: CurrentUser
) -> dict[str, Any]:
    """Step 5-7: confirmed import in a single transaction, then a result report."""
    job = OwnedRepository(db, RestoreJob, user.id).get(job_id)
    if job is None:
        raise NotFoundError("Restore not found. Upload the backup again.")
    if job.status != "staged":
        raise AppError(f"This restore is already {job.status}")
    storage = get_storage()
    if job.expires_at < utcnow() or not storage.exists(job.storage_key):
        job.status = "expired"
        db.commit()
        raise AppError("This restore expired. Upload the backup again.")
    with storage.open(job.storage_key) as f:
        raw = f.read()
    parsed = backup_service.parse_backup(raw, job.filename)
    try:
        result = backup_service.restore(
            db,
            user,
            parsed,
            raw if raw[:4] == b"PK\x03\x04" else None,
            strategy=data.strategy,
            restore_preferences=data.restore_preferences,
        )
    except AppError:
        job = db.get(RestoreJob, job_id)
        if job:
            job.status = "failed"
            db.commit()
        raise
    job = db.get(RestoreJob, job_id)
    assert job is not None
    job.status = "completed"
    job.result = result
    audit.record(
        db, "data.restored", user_id=user.id, request=request, metadata={"job_id": str(job_id), **result["totals"]}
    )
    db.commit()
    storage.delete(job.storage_key)
    return result


@router.delete("/restore/{job_id}", status_code=204)
def restore_cancel(job_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    job = OwnedRepository(db, RestoreJob, user.id).get(job_id)
    if job is None:
        raise NotFoundError("Restore not found")
    get_storage().delete(job.storage_key)
    OwnedRepository(db, RestoreJob, user.id).delete(job)
