import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, or_, select

from app.api.crud import tag_filter
from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.core.rate_limit import rate_limit
from app.models import Document, DocumentText
from app.repositories.owned import OwnedRepository
from app.schemas.common import OptionalStr, ORMModel, Page, RequiredStr, Tags, normalize_tags
from app.services import audit, documents_service
from app.services.storage import get_storage
from app.utils.pagination import PageParams, page_params
from app.utils.text import escape_like

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentRead(ORMModel):
    id: uuid.UUID
    title: str
    original_filename: str
    extension: str
    content_type: str
    size_bytes: int
    sha256: str
    folder: str | None
    tags: list[str]
    is_favorite: bool
    page_count: int | None
    text_status: str
    text_error: str | None
    text_chars: int | None
    indexed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentUpdate(BaseModel):
    title: RequiredStr | None = Field(default=None, max_length=300)
    folder: OptionalStr = Field(default=None, max_length=100)
    tags: Tags | None = None
    is_favorite: bool | None = None


class DocumentTextPage(BaseModel):
    content: str
    offset: int
    total_chars: int
    has_more: bool


def _get(db: DbSession, user: CurrentUser, document_id: uuid.UUID) -> Document:
    doc = OwnedRepository(db, Document, user.id).get(document_id)
    if doc is None:
        raise NotFoundError("Document not found")
    return doc


@router.post(
    "",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("upload", 60, 60))],
)
def upload_document(
    request: Request,
    background: BackgroundTasks,
    db: DbSession,
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
    folder: Annotated[str | None, Form(max_length=100)] = None,
    tags: Annotated[str | None, Form(max_length=500)] = None,
) -> DocumentRead:
    declared = request.headers.get("content-length")
    doc = documents_service.store_upload(
        db,
        user,
        file.file,
        file.filename or "document",
        folder=(folder or "").strip() or None,
        tags=normalize_tags((tags or "").split(",")),
        declared_size=file.size
        if file.size is not None
        else (int(declared) if declared and declared.isdigit() else None),
    )
    audit.record(db, "document.uploaded", user_id=user.id, request=request, metadata={"document_id": str(doc.id)})
    db.commit()
    if doc.text_status == "pending":
        background.add_task(documents_service.process_document_by_id, doc.id)
    return DocumentRead.model_validate(doc)


@router.get("", response_model=Page[DocumentRead])
def list_documents(
    db: DbSession,
    user: CurrentUser,
    page: Annotated[PageParams, Depends(page_params)],
    q: str | None = Query(default=None, max_length=200),
    folder: str | None = Query(default=None, max_length=100),
    tag: str | None = Query(default=None, max_length=40),
    type_: Literal["pdf", "docx", "xlsx", "text", "image"] | None = Query(default=None, alias="type"),
    favorite: bool | None = None,
    sort: Literal["created", "title", "size"] = "created",
) -> Page[DocumentRead]:
    filters: list[ColumnElement[bool]] = []
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(Document.title.ilike(pattern, escape="\\"), Document.original_filename.ilike(pattern, escape="\\"))
        )
    if folder is not None:
        filters.append(Document.folder.is_(None) if folder == "" else Document.folder == folder)
    if tag:
        clause = tag_filter(Document.tags)(tag, user)
        if clause is not None:
            filters.append(clause)
    if type_ == "text":
        filters.append(Document.extension.in_(documents_service.TEXT_EXTS))
    elif type_ == "image":
        filters.append(Document.extension.in_(documents_service.IMAGE_EXTS))
    elif type_:
        filters.append(Document.extension == type_)
    if favorite is not None:
        filters.append(Document.is_favorite.is_(favorite))
    orders: dict[str, list[Any]] = {
        "created": [Document.created_at.desc()],
        "title": [func.lower(Document.title)],
        "size": [Document.size_bytes.desc()],
    }
    order = orders[sort]
    items, total = OwnedRepository(db, Document, user.id).list(
        filters=filters, order_by=order, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[DocumentRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset
    )


@router.get("/storage", response_model=dict[str, int | bool])
def storage_usage(db: DbSession, user: CurrentUser) -> dict[str, int | bool]:
    s = get_settings()
    count = db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user.id)) or 0
    return {
        "used_bytes": documents_service.used_bytes(db, user.id),
        "quota_bytes": s.user_storage_quota_mb * 1024 * 1024,
        "max_upload_bytes": s.max_upload_mb * 1024 * 1024,
        "count": count,
        "ocr_available": documents_service.ocr_available(),
    }


@router.get("/folders", response_model=list[dict[str, object]])
def folders(db: DbSession, user: CurrentUser) -> list[dict[str, object]]:
    rows = db.execute(
        select(Document.folder, func.count())
        .where(Document.user_id == user.id)
        .group_by(Document.folder)
        .order_by(Document.folder.nulls_first())
    ).all()
    return [{"name": f, "count": n} for f, n in rows]


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(document_id: uuid.UUID, db: DbSession, user: CurrentUser) -> DocumentRead:
    return DocumentRead.model_validate(_get(db, user, document_id))


@router.patch("/{document_id}", response_model=DocumentRead)
def update_document(document_id: uuid.UUID, data: DocumentUpdate, db: DbSession, user: CurrentUser) -> DocumentRead:
    doc = _get(db, user, document_id)
    values = data.model_dump(exclude_unset=True)
    doc = OwnedRepository(db, Document, user.id).update(doc, values)
    if "title" in values:
        from sqlalchemy import update

        from app.models import KnowledgeChunk

        db.execute(
            update(KnowledgeChunk)
            .where(KnowledgeChunk.source_type == "document", KnowledgeChunk.source_id == doc.id)
            .values(title=doc.title)
        )
        db.commit()
    return DocumentRead.model_validate(doc)


@router.get("/{document_id}/download")
def download(
    document_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    inline: bool = Query(default=False, description="Display in the browser (safe types only)"),
) -> StreamingResponse:
    doc = _get(db, user, document_id)
    storage = get_storage()
    if not storage.exists(doc.storage_key):
        raise NotFoundError("The file is missing from storage")
    show_inline = inline and doc.extension in documents_service.INLINE_SAFE
    media = doc.content_type
    if doc.extension in documents_service.TEXT_EXTS:
        media = "text/plain; charset=utf-8"  # never let a browser render user text as HTML

    def body() -> Iterator[bytes]:
        with storage.open(doc.storage_key) as f:
            while chunk := f.read(256 * 1024):
                yield chunk

    disposition = "inline" if show_inline else "attachment"
    filename = quote(doc.original_filename)
    return StreamingResponse(
        body(),
        media_type=media,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{filename}",
            "Content-Length": str(doc.size_bytes),
            "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{document_id}/text", response_model=DocumentTextPage)
def document_text(
    document_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50_000, ge=1, le=200_000),
) -> DocumentTextPage:
    doc = _get(db, user, document_id)
    text = db.get(DocumentText, doc.id)
    if text is None:
        raise AppError(
            "Text isn't available for this document yet"
            if doc.text_status in ("pending", "processing")
            else "No text could be extracted from this document"
        )
    content = text.content
    return DocumentTextPage(
        content=content[offset : offset + limit],
        offset=offset,
        total_chars=len(content),
        has_more=offset + limit < len(content),
    )


@router.post("/{document_id}/reindex", response_model=DocumentRead)
def reindex(document_id: uuid.UUID, background: BackgroundTasks, db: DbSession, user: CurrentUser) -> DocumentRead:
    doc = _get(db, user, document_id)
    if doc.extension in documents_service.IMAGE_EXTS and not documents_service.ocr_available():
        raise AppError("OCR isn't available on this server, so text can't be extracted from images")
    doc.text_status = "pending"
    doc.text_error = None
    db.commit()
    background.add_task(documents_service.process_document_by_id, doc.id)
    return DocumentRead.model_validate(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: uuid.UUID, request: Request, db: DbSession, user: CurrentUser) -> None:
    doc = _get(db, user, document_id)
    audit.record(db, "document.deleted", user_id=user.id, request=request, metadata={"document_id": str(doc.id)})
    documents_service.delete_document(db, doc)
