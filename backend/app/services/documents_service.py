"""Secure document storage, validation and text extraction.

- Files live outside the web root under `users/{user_id}/documents/{uuid}`; the original
  file name is never part of the path.
- A file must have an allowed extension *and* matching content (magic bytes / structure).
- Uploads are streamed to storage in 1 MiB chunks with a hard size limit and a per-user quota.
- Extraction caps pages, rows and characters so a huge file cannot exhaust memory.
"""

import csv
import hashlib
import io
import shutil
import uuid
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import BinaryIO

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.models import Document, DocumentText, User
from app.services import knowledge_service
from app.services.storage import get_storage
from app.utils.text import safe_filename
from app.utils.time import utcnow

log = get_logger(__name__)

TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
}
IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}
TEXT_EXTS = {"txt", "md", "csv"}
# Types the browser may display inline (never HTML/SVG, which could run script).
INLINE_SAFE = {"pdf", "png", "jpg", "jpeg", "gif", "webp", "txt", "md", "csv"}

MAX_CHARS = 2_000_000
MAX_PDF_PAGES = 1_000
MAX_SHEET_ROWS = 20_000


class UploadTooLargeError(AppError):
    status_code = 413
    code = "file_too_large"


class QuotaExceededError(AppError):
    status_code = 413
    code = "storage_quota_exceeded"


def extension_of(filename: str) -> str:
    name = safe_filename(filename)
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def sniff_ok(ext: str, head: bytes) -> bool:
    if ext == "pdf":
        return head.startswith(b"%PDF-")
    if ext in ("docx", "xlsx"):
        return head.startswith(b"PK\x03\x04")
    if ext == "png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == "gif":
        return head.startswith((b"GIF87a", b"GIF89a"))
    if ext == "webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext in TEXT_EXTS:
        if b"\x00" in head:
            return False
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as e:
            # A multi-byte character may be cut at the end of the sample.
            return e.start >= len(head) - 4
        return True
    return False


# Limits for ZIP-based formats (DOCX/XLSX/backup ZIPs). Python's zipfile enforces each entry's
# declared size while reading, so checking the declared sizes up front is sufficient.
MAX_ZIP_UNCOMPRESSED = 250 * 1024 * 1024
MAX_ZIP_RATIO = 200
MAX_ZIP_ENTRIES = 10_000


def zip_is_safe(z: zipfile.ZipFile) -> bool:
    """Rejects decompression bombs: too many entries, too large when expanded, or an entry
    that expands suspiciously far (only checked for entries over 1 MB expanded)."""
    infos = z.infolist()
    if len(infos) > MAX_ZIP_ENTRIES:
        return False
    total = 0
    for i in infos:
        total += i.file_size
        if total > MAX_ZIP_UNCOMPRESSED:
            return False
        if i.file_size > 1024 * 1024 and i.file_size > MAX_ZIP_RATIO * max(i.compress_size, 1):
            return False
    return True


class UnsafeArchiveError(AppError):
    code = "unsafe_archive"


def office_structure_ok(ext: str, f: BinaryIO) -> bool:
    try:
        with zipfile.ZipFile(f) as z:
            if not zip_is_safe(z):
                raise UnsafeArchiveError("This file expands to an unsafe size when opened, so it was rejected.")
            names = set(z.namelist())
    except zipfile.BadZipFile:
        return False
    return ("word/document.xml" in names) if ext == "docx" else ("xl/workbook.xml" in names)


def used_bytes(db: Session, user_id: uuid.UUID) -> int:
    return int(
        db.scalar(select(func.coalesce(func.sum(Document.size_bytes), 0)).where(Document.user_id == user_id)) or 0
    )


def ocr_available() -> bool:
    return get_settings().ocr_enabled and shutil.which("tesseract") is not None


class _HashingReader:
    """Wraps an upload stream: hashes, counts and enforces the size limit while copying."""

    def __init__(self, src: BinaryIO, head: bytes, limit: int) -> None:
        self.src, self.pending, self.limit = src, head, limit
        self.size = 0
        self.sha = hashlib.sha256()

    def read(self, n: int = -1) -> bytes:
        if self.pending:
            chunk, self.pending = self.pending, b""
        else:
            chunk = self.src.read(n if n > 0 else 1024 * 1024)
        self.size += len(chunk)
        if self.size > self.limit:
            raise UploadTooLargeError(f"Files can be at most {self.limit // (1024 * 1024)} MB")
        self.sha.update(chunk)
        return chunk


def store_upload(
    db: Session,
    user: User,
    src: BinaryIO,
    filename: str,
    *,
    folder: str | None,
    tags: list[str],
    declared_size: int | None,
) -> Document:
    s = get_settings()
    limit = s.max_upload_mb * 1024 * 1024
    name = safe_filename(filename, "document")
    ext = extension_of(name)
    if ext not in TYPES:
        raise AppError("This file type isn't supported. Upload PDF, DOCX, XLSX, TXT, MD, CSV or an image.")
    if declared_size is not None and declared_size > limit:
        raise UploadTooLargeError(f"Files can be at most {s.max_upload_mb} MB")
    quota = s.user_storage_quota_mb * 1024 * 1024
    used = used_bytes(db, user.id)
    if used + (declared_size or 0) > quota:
        raise QuotaExceededError("Your document storage is full. Delete files to free space.")
    head = src.read(8192)
    if not head:
        raise AppError("The file is empty")
    if not sniff_ok(ext, head):
        raise AppError(f"The file content doesn't match a valid .{ext} file")

    storage = get_storage()
    doc_id = uuid.uuid4()
    key = f"users/{user.id}/documents/{doc_id}"
    reader = _HashingReader(src, head, limit)
    try:
        size = storage.save(key, reader)  # type: ignore[arg-type]
        if used + size > quota:
            raise QuotaExceededError("Your document storage is full. Delete files to free space.")
        if ext in ("docx", "xlsx"):
            with storage.open(key) as f:
                if not office_structure_ok(ext, f):
                    raise AppError(f"The file isn't a valid .{ext} document")
        from app.services import virus_scan

        if virus_scan.enabled():
            try:
                f = storage.open(key)
            except OSError:
                # e.g. host antivirus quarantined the file the moment it was written
                raise virus_scan.VirusDetectedError(
                    "The file couldn't be read after upload (it may have been blocked by security software)."
                ) from None
            with f:
                virus_scan.check(f)
    except Exception:
        storage.delete(key)
        raise
    title = name.rsplit(".", 1)[0][:300] or name
    doc = Document(
        id=doc_id,
        user_id=user.id,
        title=title,
        original_filename=name,
        extension=ext,
        content_type=TYPES[ext],
        size_bytes=size,
        sha256=reader.sha.hexdigest(),
        storage_key=key,
        folder=folder,
        tags=tags,
        text_status="pending" if ext not in IMAGE_EXTS or ocr_available() else "unsupported",
        text_error=None if ext not in IMAGE_EXTS or ocr_available() else "OCR isn't available on this server",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


# ------------------------------------------------------------------ extraction
@dataclass
class Extracted:
    pages: list[tuple[str | None, str]]
    page_count: int | None


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def _limited(parts: Iterator[tuple[str | None, str]]) -> list[tuple[str | None, str]]:
    out, total = [], 0
    for loc, text in parts:
        if not text.strip():
            continue
        remaining = MAX_CHARS - total
        if remaining <= 0:
            break
        text = text[:remaining]
        total += len(text)
        out.append((loc, text))
    return out


def extract(ext: str, f: BinaryIO) -> Extracted:
    if ext in ("docx", "xlsx"):
        if not office_structure_ok(ext, f):
            raise RuntimeError(f"The file isn't a valid .{ext} document")
        f.seek(0)
    if ext == "pdf":
        from pypdf import PdfReader

        reader = PdfReader(f)
        n = len(reader.pages)

        def pdf_pages() -> Iterator[tuple[str | None, str]]:
            for i, page in enumerate(reader.pages[:MAX_PDF_PAGES]):
                yield f"page {i + 1}", page.extract_text() or ""

        return Extracted(_limited(pdf_pages()), n)
    if ext == "docx":
        import docx

        d = docx.Document(f)
        lines = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                lines.append(" | ".join(c.text.strip() for c in row.cells))
        return Extracted(_limited(iter([(None, "\n".join(lines))])), None)
    if ext == "xlsx":
        from openpyxl import load_workbook

        wb = load_workbook(f, read_only=True, data_only=True)

        def sheets() -> Iterator[tuple[str | None, str]]:
            rows_seen = 0
            for ws in wb.worksheets:
                buf = io.StringIO()
                w = csv.writer(buf)
                for row in ws.iter_rows(values_only=True):
                    rows_seen += 1
                    if rows_seen > MAX_SHEET_ROWS:
                        break
                    if any(c is not None for c in row):
                        w.writerow(["" if c is None else c for c in row])
                yield f"sheet {ws.title}"[:60], buf.getvalue()

        try:
            return Extracted(_limited(sheets()), len(wb.worksheets))
        finally:
            wb.close()
    if ext in TEXT_EXTS:
        data = f.read(MAX_CHARS * 2)
        return Extracted(_limited(iter([(None, _decode(data))])), None)
    if ext in IMAGE_EXTS:
        if not ocr_available():
            raise RuntimeError("OCR isn't available on this server")
        import pytesseract
        from PIL import Image

        img = Image.open(f)
        img.thumbnail((4000, 4000))
        return Extracted(_limited(iter([(None, pytesseract.image_to_string(img))])), None)
    raise RuntimeError("Unsupported type")


def process_document(db: Session, doc: Document) -> None:
    doc.text_status = "processing"
    db.commit()
    try:
        with get_storage().open(doc.storage_key) as f:
            result = extract(doc.extension, f)
        text = "\n\n".join(t for _, t in result.pages)
        existing = db.get(DocumentText, doc.id)
        if existing:
            existing.content = text
        else:
            db.add(DocumentText(document_id=doc.id, user_id=doc.user_id, content=text))
        knowledge_service.index_pages(db, doc.user_id, doc.id, doc.title, result.pages)
        doc.page_count = result.page_count
        doc.text_chars = len(text)
        doc.text_status = "ready"
        doc.text_error = None if text.strip() else "No text found (scanned PDFs need OCR)"
        doc.indexed_at = utcnow()
        db.commit()
    except Exception as exc:
        db.rollback()
        log.warning("document_extraction_failed", document_id=str(doc.id), error=type(exc).__name__)
        doc = db.get(Document, doc.id)  # type: ignore[assignment]
        if doc is not None:
            doc.text_status = "failed"
            doc.text_error = (str(exc) or type(exc).__name__)[:300]
            db.commit()


def process_document_by_id(document_id: uuid.UUID) -> None:
    """Background-task entry point with its own session."""
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if doc is not None and doc.text_status == "pending":
            process_document(db, doc)


def process_pending_documents(db: Session, limit: int = 5) -> int:
    """Scheduler job: pending documents, and ones stuck in 'processing' for 10+ minutes."""
    stale = utcnow() - timedelta(minutes=10)
    docs = db.scalars(
        select(Document)
        .where(
            or_(
                Document.text_status == "pending",
                (Document.text_status == "processing") & (Document.updated_at < stale),
            )
        )
        .order_by(Document.created_at)
        .limit(limit)
    ).all()
    for d in docs:
        process_document(db, d)
    return len(docs)


def delete_document(db: Session, doc: Document) -> None:
    key = doc.storage_key
    knowledge_service.delete_source(db, "document", doc.id)
    db.delete(doc)
    db.commit()
    get_storage().delete(key)


def delete_all_user_files(db: Session, user_id: uuid.UUID) -> None:
    storage = get_storage()
    for key in db.scalars(select(Document.storage_key).where(Document.user_id == user_id)).all():
        storage.delete(key)
