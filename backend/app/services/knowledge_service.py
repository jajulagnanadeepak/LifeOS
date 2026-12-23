"""Chunk index for notes and documents: keyword search for everyone, semantic search when allowed.

Privacy: chunks are always stored locally with a Postgres `tsvector`. Embeddings require
sending text to the AI provider, so they are computed only when AI is configured *and*
the user enabled "Use my notes and documents with AI" (privacy_ai_use_personal_data).
Turning that setting off clears the user's embeddings.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import delete, exists, func, literal_column, select, update
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import KnowledgeChunk, Note, UserSettings
from app.services.ai.provider import AIError, get_embedding_provider
from app.utils.text import chunk_text
from app.utils.time import utcnow

log = get_logger(__name__)


@dataclass(frozen=True)
class Passage:
    chunk_id: uuid.UUID
    source_type: str
    source_id: uuid.UUID
    title: str
    location: str | None
    content: str
    score: float


def delete_source(db: Session, source_type: str, source_id: uuid.UUID) -> None:
    db.execute(
        delete(KnowledgeChunk).where(KnowledgeChunk.source_type == source_type, KnowledgeChunk.source_id == source_id)
    )


def index_note(db: Session, note: Note) -> int:
    """Re-chunks a note (caller commits)."""
    delete_source(db, "note", note.id)
    body = f"{note.title}\n\n{note.content}".strip()
    pieces = chunk_text(body)
    for i, piece in enumerate(pieces):
        db.add(
            KnowledgeChunk(
                user_id=note.user_id,
                source_type="note",
                source_id=note.id,
                chunk_index=i,
                title=note.title[:300],
                content=piece,
            )
        )
    return len(pieces)


def index_unindexed_notes(db: Session, limit: int = 200) -> int:
    """Scheduler job: indexes notes that have no chunks yet (e.g. notes created before the
    index existed, or restored from an old export). Idempotent."""
    rows = db.scalars(
        select(Note)
        .where(
            ~exists().where(KnowledgeChunk.source_type == "note", KnowledgeChunk.source_id == Note.id),
            (func.length(Note.content) > 0) | (func.length(Note.title) > 0),
        )
        .limit(limit)
    ).all()
    for n in rows:
        index_note(db, n)
    db.commit()
    return len(rows)


def index_pages(
    db: Session, user_id: uuid.UUID, source_id: uuid.UUID, title: str, pages: Sequence[tuple[str | None, str]]
) -> int:
    """Chunks document text. `pages` is [(location label, text)]; caller commits."""
    delete_source(db, "document", source_id)
    n = 0
    for location, text in pages:
        for piece in chunk_text(text):
            db.add(
                KnowledgeChunk(
                    user_id=user_id,
                    source_type="document",
                    source_id=source_id,
                    chunk_index=n,
                    title=title[:300],
                    content=piece,
                    location=location,
                )
            )
            n += 1
    return n


def user_allows_ai(db: Session, user_id: uuid.UUID) -> bool:
    s = db.get(UserSettings, user_id)
    return bool(s and s.privacy_ai_use_personal_data)


def clear_embeddings(db: Session, user_id: uuid.UUID) -> None:
    db.execute(update(KnowledgeChunk).where(KnowledgeChunk.user_id == user_id).values(embedding=None, embedded_at=None))


def embed_pending_chunks(db: Session, batch: int = 64) -> int:
    """Scheduler job: embeds chunks of users who allowed AI to use their data."""
    provider = get_embedding_provider()
    if not provider.is_configured():
        return 0
    rows = db.scalars(
        select(KnowledgeChunk)
        .join(UserSettings, UserSettings.user_id == KnowledgeChunk.user_id)
        .where(KnowledgeChunk.embedding.is_(None), UserSettings.privacy_ai_use_personal_data.is_(True))
        .order_by(KnowledgeChunk.created_at)
        .limit(batch)
    ).all()
    if not rows:
        return 0
    try:
        vectors = provider.embed([f"{r.title}\n{r.content}" for r in rows], task="document")
    except AIError as exc:
        log.warning("embedding_failed", error=str(exc))
        return 0
    now = utcnow()
    for r, v in zip(rows, vectors, strict=True):
        r.embedding = v
        r.embedded_at = now
    db.commit()
    return len(rows)


def embedding_counts(db: Session, user_id: uuid.UUID) -> tuple[int, int]:
    total, embedded = db.execute(
        select(func.count(), func.count(KnowledgeChunk.embedding)).where(KnowledgeChunk.user_id == user_id)
    ).one()
    return int(total), int(embedded)


def keyword_search(
    db: Session,
    user_id: uuid.UUID,
    query: str,
    *,
    k: int = 8,
    source_types: Sequence[str] | None = None,
    source_ids: Sequence[uuid.UUID] | None = None,
) -> list[Passage]:
    tsq = func.websearch_to_tsquery("simple", query)
    stmt = select(KnowledgeChunk, func.ts_rank(KnowledgeChunk.tsv, tsq).label("rank")).where(
        KnowledgeChunk.user_id == user_id, KnowledgeChunk.tsv.op("@@")(tsq)
    )
    if source_types:
        stmt = stmt.where(KnowledgeChunk.source_type.in_(source_types))
    if source_ids is not None:
        stmt = stmt.where(KnowledgeChunk.source_id.in_(source_ids))
    rows = db.execute(stmt.order_by(literal_column("rank").desc()).limit(k)).all()
    if not rows:
        # Fall back to OR-matching individual words so partial questions still find passages.
        words = [w for w in "".join(c if c.isalnum() else " " for c in query.lower()).split() if len(w) > 2][:12]
        if words:
            tsq2 = func.to_tsquery("simple", " | ".join(f"{w}:*" for w in words))
            stmt2 = select(KnowledgeChunk, func.ts_rank(KnowledgeChunk.tsv, tsq2).label("rank")).where(
                KnowledgeChunk.user_id == user_id, KnowledgeChunk.tsv.op("@@")(tsq2)
            )
            if source_types:
                stmt2 = stmt2.where(KnowledgeChunk.source_type.in_(source_types))
            if source_ids is not None:
                stmt2 = stmt2.where(KnowledgeChunk.source_id.in_(source_ids))
            rows = db.execute(stmt2.order_by(literal_column("rank").desc()).limit(k)).all()
    return [_passage(c, float(rank)) for c, rank in rows]


def semantic_search(
    db: Session,
    user_id: uuid.UUID,
    query: str,
    *,
    k: int = 8,
    source_types: Sequence[str] | None = None,
    source_ids: Sequence[uuid.UUID] | None = None,
) -> list[Passage]:
    provider = get_embedding_provider()
    if not provider.is_configured() or not user_allows_ai(db, user_id):
        return []
    try:
        qvec = provider.embed([query], task="query")[0]
    except AIError as exc:
        log.warning("query_embedding_failed", error=str(exc))
        return []
    dist = KnowledgeChunk.embedding.cosine_distance(qvec)
    stmt = select(KnowledgeChunk, dist.label("dist")).where(
        KnowledgeChunk.user_id == user_id, KnowledgeChunk.embedding.is_not(None)
    )
    if source_types:
        stmt = stmt.where(KnowledgeChunk.source_type.in_(source_types))
    if source_ids is not None:
        stmt = stmt.where(KnowledgeChunk.source_id.in_(source_ids))
    rows = db.execute(stmt.order_by(dist).limit(k)).all()
    return [_passage(c, 1.0 - float(d)) for c, d in rows]


def retrieve(
    db: Session,
    user_id: uuid.UUID,
    query: str,
    *,
    k: int = 8,
    source_types: Sequence[str] | None = None,
    source_ids: Sequence[uuid.UUID] | None = None,
) -> list[Passage]:
    """Hybrid retrieval (reciprocal rank fusion of semantic and keyword results)."""
    sem = semantic_search(db, user_id, query, k=k, source_types=source_types, source_ids=source_ids)
    kw = keyword_search(db, user_id, query, k=k, source_types=source_types, source_ids=source_ids)
    scores: dict[uuid.UUID, float] = {}
    by_id: dict[uuid.UUID, Passage] = {}
    for results in (sem, kw):
        for rank, p in enumerate(results):
            scores[p.chunk_id] = scores.get(p.chunk_id, 0.0) + 1.0 / (60 + rank)
            by_id.setdefault(p.chunk_id, p)
    ordered = sorted(scores, key=lambda cid: scores[cid], reverse=True)[:k]
    return [by_id[c] for c in ordered]


def first_chunks(db: Session, user_id: uuid.UUID, source_ids: Sequence[uuid.UUID], k: int = 8) -> list[Passage]:
    """Opening passages of the given sources (used when a question matches nothing specific)."""
    rows = db.scalars(
        select(KnowledgeChunk)
        .where(KnowledgeChunk.user_id == user_id, KnowledgeChunk.source_id.in_(source_ids))
        .order_by(KnowledgeChunk.source_id, KnowledgeChunk.chunk_index)
        .limit(k)
    ).all()
    return [_passage(c, 0.0) for c in rows]


def _passage(c: KnowledgeChunk, score: float) -> Passage:
    return Passage(c.id, c.source_type, c.source_id, c.title, c.location, c.content, score)
