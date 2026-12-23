"""Universal search across the user's own records.

Each source matches with PostgreSQL full-text search (`websearch_to_tsquery`, ranked with
`ts_rank`) OR a case-insensitive substring match, so both whole words and partial words work.
Document contents come from the indexed `knowledge_chunks` (GIN index). Optional semantic
matches (pgvector) are added for notes and documents when AI is configured and allowed.
Every query is filtered by `user_id`.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, String, cast, func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.models import (
    Bookmark,
    CalendarEvent,
    Document,
    InterviewQuestion,
    JobApplication,
    KnowledgeChunk,
    LearningGoal,
    Note,
    PracticeRecord,
    Project,
    Reminder,
    Skill,
    Task,
    Transaction,
)
from app.schemas.search import SearchGroup, SearchHit, SearchResponse, SearchType
from app.services import knowledge_service
from app.utils.text import escape_like, snippet


def _escape_like(q: str) -> str:  # Phase 1 name
    return escape_like(q)


@dataclass(frozen=True)
class _Source:
    type: SearchType
    label: str
    model: Any
    fields: tuple[str, ...]
    title: Callable[[Any], str]
    body: Callable[[Any], str | None]
    url: Callable[[Any], str]
    extra: Callable[[], list[ColumnElement[bool]]] = lambda: []


def _money(r: Any) -> str:
    return f"{'+' if r.kind == 'income' else ''}{r.currency} {r.amount} · {r.category} · {r.spent_on.isoformat()}"


SOURCES: tuple[_Source, ...] = (
    _Source(
        "task",
        "Tasks",
        Task,
        ("title", "description", "category"),
        lambda r: r.title,
        lambda r: r.description,
        lambda r: f"/my-day?task={r.id}",
    ),
    _Source(
        "project",
        "Projects",
        Project,
        ("name", "description"),
        lambda r: r.name,
        lambda r: r.description,
        lambda r: f"/my-day?tab=projects&project={r.id}",
    ),
    _Source(
        "note",
        "Notes",
        Note,
        ("title", "folder"),  # bodies are matched through the indexed knowledge_chunks
        lambda r: r.title,
        lambda r: r.content,
        lambda r: f"/vault?note={r.id}",
        lambda: [Note.kind == "note"],
    ),
    _Source(
        "idea",
        "Ideas",
        Note,
        ("title", "category"),
        lambda r: r.title,
        lambda r: r.content,
        lambda r: f"/vault?tab=ideas&note={r.id}",
        lambda: [Note.kind == "idea"],
    ),
    _Source(
        "document",
        "Documents",
        Document,
        ("title", "original_filename", "folder"),
        lambda r: r.title,
        lambda r: r.original_filename,
        lambda r: f"/vault?tab=documents&document={r.id}",
    ),
    _Source(
        "event",
        "Events",
        CalendarEvent,
        ("title", "description", "location"),
        lambda r: r.title,
        lambda r: r.location or r.description,
        lambda r: f"/calendar?event={r.id}",
    ),
    _Source(
        "bookmark",
        "Bookmarks",
        Bookmark,
        ("title", "description", "url", "category"),
        lambda r: r.title,
        lambda r: r.url,
        lambda r: f"/vault?tab=bookmarks&bookmark={r.id}",
    ),
    _Source(
        "reminder",
        "Reminders",
        Reminder,
        ("title", "notes"),
        lambda r: r.title,
        lambda r: r.notes,
        lambda r: f"/my-day?reminder={r.id}",
    ),
    _Source(
        "expense",
        "Money",
        Transaction,
        ("description", "category", "notes"),
        lambda r: r.description,
        _money,
        lambda r: f"/finance?tab=transactions&transaction={r.id}",
    ),
    _Source(
        "skill",
        "Skills",
        Skill,
        ("name", "category", "notes"),
        lambda r: r.name,
        lambda r: f"Level {r.current_level}/{r.target_level}",
        lambda r: f"/learning?tab=skills&skill={r.id}",
    ),
    _Source(
        "goal",
        "Learning goals",
        LearningGoal,
        ("title", "description"),
        lambda r: r.title,
        lambda r: r.description,
        lambda r: f"/learning?tab=goals&goal={r.id}",
    ),
    _Source(
        "practice",
        "Practice",
        PracticeRecord,
        ("title", "topic", "notes", "mistakes"),
        lambda r: r.title,
        lambda r: r.topic,
        lambda r: f"/learning?tab=practice&practice={r.id}",
    ),
    _Source(
        "application",
        "Job applications",
        JobApplication,
        ("company", "role", "notes"),
        lambda r: f"{r.role} · {r.company}",
        lambda r: r.status,
        lambda r: f"/learning?tab=career&application={r.id}",
    ),
    _Source(
        "question",
        "Interview questions",
        InterviewQuestion,
        ("question", "topic", "answer"),
        lambda r: r.question[:200],
        lambda r: r.answer,
        lambda r: f"/learning?tab=interview&question={r.id}",
    ),
)


def _chunk_hits(db: Session, user_id: uuid.UUID, q: str, source_type: str, limit: int) -> dict[uuid.UUID, str]:
    """Source ids whose indexed text matches (stored tsvector, GIN-indexed) -> best passage.
    Long bodies (note content, document text) are searched here instead of being re-parsed
    on every query."""
    tsq = func.websearch_to_tsquery("simple", q)
    pattern = f"%{escape_like(q)}%"
    rows = db.execute(
        select(KnowledgeChunk.source_id, KnowledgeChunk.content, func.ts_rank(KnowledgeChunk.tsv, tsq).label("rank"))
        .where(
            KnowledgeChunk.user_id == user_id,
            KnowledgeChunk.source_type == source_type,
            or_(KnowledgeChunk.tsv.op("@@")(tsq), KnowledgeChunk.content.ilike(pattern, escape="\\")),
        )
        .order_by(literal_column("rank").desc())
        .limit(limit * 4)
    ).all()
    seen: dict[uuid.UUID, str] = {}
    for sid, content, _ in rows:
        seen.setdefault(sid, content)
    return seen


def _document_content_hits(db: Session, user_id: uuid.UUID, q: str, limit: int) -> list[tuple[Document, str]]:
    seen = _chunk_hits(db, user_id, q, "document", limit)
    if not seen:
        return []
    docs = db.scalars(select(Document).where(Document.user_id == user_id, Document.id.in_(list(seen)))).all()
    return [(d, seen[d.id]) for d in docs][:limit]


def search(
    db: Session,
    user_id: uuid.UUID,
    query: str,
    types: set[SearchType] | None = None,
    per_group: int = 5,
    semantic: bool = False,
) -> SearchResponse:
    q = query.strip()
    pattern = f"%{escape_like(q)}%"
    tsq = func.websearch_to_tsquery("simple", q)
    groups: list[SearchGroup] = []
    for src in SOURCES:
        if types and src.type not in types:
            continue
        cols = [cast(getattr(src.model, f), String) for f in src.fields]
        doc = func.to_tsvector("simple", func.concat_ws(" ", *cols))
        rank = func.ts_rank(doc, tsq)
        conds = [doc.op("@@")(tsq), *[c.ilike(pattern, escape="\\") for c in cols]]
        rows = db.execute(
            select(src.model, rank.label("rank"))
            .where(src.model.user_id == user_id, or_(*conds), *src.extra())
            .order_by(literal_column("rank").desc(), src.model.updated_at.desc())
            .limit(per_group)
        ).all()
        hits = [
            SearchHit(
                id=r.id,
                type=src.type,
                title=src.title(r),
                snippet=snippet(src.body(r), q) if src.type not in ("expense", "skill") else src.body(r),
                url=src.url(r),
                updated_at=r.updated_at,
                score=float(score),
            )
            for r, score in rows
        ]
        if src.type in ("note", "idea") and len(hits) < per_group:
            have = {h.id for h in hits}
            matches = _chunk_hits(db, user_id, q, "note", per_group)
            if matches:
                kind = "note" if src.type == "note" else "idea"
                notes = db.scalars(
                    select(Note).where(Note.user_id == user_id, Note.kind == kind, Note.id.in_(list(matches)))
                ).all()
                for n in notes:
                    if n.id not in have and len(hits) < per_group:
                        hits.append(
                            SearchHit(
                                id=n.id,
                                type=src.type,
                                title=n.title,
                                snippet=snippet(matches[n.id], q),
                                url=src.url(n),
                                updated_at=n.updated_at,
                            )
                        )
        if src.type == "document" and len(hits) < per_group:
            have = {h.id for h in hits}
            for d, content in _document_content_hits(db, user_id, q, per_group):
                if d.id not in have and len(hits) < per_group:
                    hits.append(
                        SearchHit(
                            id=d.id,
                            type="document",
                            title=d.title,
                            snippet=snippet(content, q),
                            url=src.url(d),
                            updated_at=d.updated_at,
                        )
                    )
        if hits:
            groups.append(SearchGroup(type=src.type, label=src.label, items=hits))

    semantic_used = False
    if semantic and (not types or types & {"note", "document"}):
        passages = knowledge_service.semantic_search(db, user_id, q, k=per_group * 2)
        semantic_used = bool(passages)
        existing = {(g.type, h.id) for g in groups for h in g.items}
        extra: list[SearchHit] = []
        for p in passages:
            t: SearchType = "document" if p.source_type == "document" else "note"
            if (t, p.source_id) in existing or any(h.id == p.source_id for h in extra):
                continue
            model: Any = Document if t == "document" else Note
            rec = db.scalar(select(model).where(model.user_id == user_id, model.id == p.source_id))
            if rec is None:
                continue
            url = f"/vault?tab=documents&document={rec.id}" if t == "document" else f"/vault?note={rec.id}"
            extra.append(
                SearchHit(
                    id=rec.id,
                    type=t,
                    title=rec.title,
                    snippet=snippet(p.content, ""),
                    url=url,
                    updated_at=rec.updated_at,
                    score=p.score,
                    semantic=True,
                )
            )
        if extra:
            groups.append(SearchGroup(type="note", label="Related by meaning", items=extra[:per_group]))
    return SearchResponse(query=q, total=sum(len(g.items) for g in groups), groups=groups, semantic_used=semantic_used)
