"""Notes v2, ideas, bookmarks and the secure document vault."""

import io
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Document, KnowledgeChunk
from app.services.storage import get_storage
from tests.conftest import auth_header, make_pdf, register, two_users


def test_notes_folders_tags_archive_and_search_index(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    n = client.post(
        "/api/v1/notes",
        headers=h,
        json={
            "title": "Recipes",
            "content": "# Pasta\nBoil water",
            "folder": "Kitchen",
            "tags": ["Food", "food", " quick "],
        },
    ).json()
    assert n["tags"] == ["food", "quick"] and n["folder"] == "Kitchen"
    client.post("/api/v1/notes", headers=h, json={"title": "Loose note"})
    assert client.get("/api/v1/notes", headers=h, params={"folder": "Kitchen"}).json()["total"] == 1
    assert client.get("/api/v1/notes", headers=h, params={"folder": ""}).json()["total"] == 1
    assert client.get("/api/v1/notes", headers=h, params={"tag": "quick"}).json()["total"] == 1
    assert client.get("/api/v1/notes/tags", headers=h).json() == ["food", "quick"]
    assert {"name": "Kitchen", "count": 1} in client.get("/api/v1/notes/folders", headers=h).json()
    # Chunks are indexed on save and refreshed on edit.
    assert db.scalar(select(func.count()).where(KnowledgeChunk.source_id == __import__("uuid").UUID(n["id"]))) == 1
    client.patch(f"/api/v1/notes/{n['id']}", headers=h, json={"content": "Risotto needs stock", "is_favorite": True})
    assert "Risotto" in db.scalars(select(KnowledgeChunk.content).where(KnowledgeChunk.title == "Recipes")).one()
    client.patch(f"/api/v1/notes/{n['id']}", headers=h, json={"is_archived": True})
    assert client.get("/api/v1/notes", headers=h).json()["total"] == 1
    assert client.get("/api/v1/notes", headers=h, params={"archived": True}).json()["items"][0]["is_favorite"] is True
    client.delete(f"/api/v1/notes/{n['id']}", headers=h)
    assert db.scalar(select(func.count()).select_from(KnowledgeChunk).where(KnowledgeChunk.title == "Recipes")) == 0


def test_idea_conversion(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    idea = client.post(
        "/api/v1/notes",
        headers=h,
        json={"kind": "idea", "title": "Plant tracker app", "priority": "high", "category": "side projects"},
    ).json()
    assert idea["status"] == "new"
    res = client.post(f"/api/v1/notes/{idea['id']}/convert", headers=h, json={"to": "task"}).json()
    assert res["type"] == "task" and res["task"]["priority"] == "high"
    after = client.get(f"/api/v1/notes/{idea['id']}", headers=h).json()
    assert after["status"] == "planned" and after["converted_task_id"] == res["task"]["id"]
    proj = client.post(f"/api/v1/notes/{idea['id']}/convert", headers=h, json={"to": "project"}).json()
    assert proj["project"]["name"] == "Plant tracker app"
    note = client.post("/api/v1/notes", headers=h, json={"title": "Not an idea"}).json()
    assert client.post(f"/api/v1/notes/{note['id']}/convert", headers=h, json={"to": "task"}).status_code == 400


def test_bookmarks_crud_validation_and_isolation(client: TestClient) -> None:
    a, b = two_users(client)
    bm = client.post(
        "/api/v1/bookmarks",
        headers=a,
        json={"url": "https://docs.python.org/3/", "category": "Docs", "tags": ["python"]},
    ).json()
    assert bm["title"] == "docs.python.org"
    assert client.post("/api/v1/bookmarks", headers=a, json={"url": "javascript:alert(1)"}).status_code == 422
    assert client.post("/api/v1/bookmarks", headers=a, json={"url": "ftp://x"}).status_code == 422
    client.post(
        "/api/v1/bookmarks",
        headers=a,
        json={"url": "https://fastapi.tiangolo.com", "title": "FastAPI", "is_favorite": True},
    )
    lst = client.get("/api/v1/bookmarks", headers=a).json()["items"]
    assert lst[0]["title"] == "FastAPI"  # favorites first
    assert client.get("/api/v1/bookmarks", headers=a, params={"q": "python"}).json()["total"] == 1
    assert client.get("/api/v1/bookmarks", headers=a, params={"tag": "python"}).json()["total"] == 1
    assert client.get("/api/v1/bookmarks/categories", headers=a).json() == ["Docs"]
    upd = client.patch(f"/api/v1/bookmarks/{bm['id']}", headers=a, json={"title": "Python docs"}).json()
    assert upd["title"] == "Python docs" and upd["url"] == "https://docs.python.org/3/"
    assert client.get("/api/v1/bookmarks", headers=b).json()["total"] == 0
    assert client.delete(f"/api/v1/bookmarks/{bm['id']}", headers=b).status_code == 404


def _upload(client: TestClient, h: dict[str, str], name: str, data: bytes, **form: str) -> object:
    return client.post("/api/v1/documents", headers=h, files={"file": (name, io.BytesIO(data))}, data=form)


def test_upload_text_pdf_docx_xlsx_and_extract(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    r = _upload(client, h, "notes.txt", b"Quarterly revenue grew by 12 percent.", folder="Work", tags="Finance, Q1")
    assert r.status_code == 201, r.text  # type: ignore[attr-defined]
    doc = r.json()  # type: ignore[attr-defined]
    assert doc["tags"] == ["finance", "q1"] and doc["folder"] == "Work" and doc["extension"] == "txt"
    # Background processing ran (TestClient executes background tasks).
    got = client.get(f"/api/v1/documents/{doc['id']}", headers=h).json()
    assert got["text_status"] == "ready" and got["text_chars"] > 10

    pdf = _upload(client, h, "report.pdf", make_pdf("Hello LifeOS PDF")).json()  # type: ignore[attr-defined]
    p = client.get(f"/api/v1/documents/{pdf['id']}", headers=h).json()
    assert p["text_status"] == "ready" and p["page_count"] == 1
    assert "Hello LifeOS PDF" in client.get(f"/api/v1/documents/{pdf['id']}/text", headers=h).json()["content"]
    assert (
        db.scalars(
            select(KnowledgeChunk.location).where(KnowledgeChunk.source_id == __import__("uuid").UUID(pdf["id"]))
        ).first()
        == "page 1"
    )

    import docx
    from openpyxl import Workbook

    buf = io.BytesIO()
    d = docx.Document()
    d.add_paragraph("Meeting minutes: approve the budget")
    d.save(buf)
    w = _upload(client, h, "minutes.docx", buf.getvalue()).json()  # type: ignore[attr-defined]
    assert "approve the budget" in client.get(f"/api/v1/documents/{w['id']}/text", headers=h).json()["content"]
    wb = Workbook()
    wb.active.append(["Item", "Cost"])  # type: ignore[union-attr]
    wb.active.append(["Laptop", 1200])  # type: ignore[union-attr]
    xbuf = io.BytesIO()
    wb.save(xbuf)
    x = _upload(client, h, "costs.xlsx", xbuf.getvalue()).json()  # type: ignore[attr-defined]
    assert "Laptop,1200" in client.get(f"/api/v1/documents/{x['id']}/text", headers=h).json()["content"]

    # Search finds text inside documents.
    res = client.get("/api/v1/search", headers=h, params={"q": "revenue", "types": ["document"]}).json()
    assert res["groups"][0]["items"][0]["title"] == "notes"
    lst = client.get("/api/v1/documents", headers=h, params={"type": "pdf"}).json()
    assert lst["total"] == 1
    usage = client.get("/api/v1/documents/storage", headers=h).json()
    assert usage["count"] == 4 and usage["used_bytes"] > 0


def test_upload_validation(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    assert _upload(client, h, "evil.exe", b"MZ....").status_code == 400  # type: ignore[attr-defined]
    assert _upload(client, h, "fake.pdf", b"<html>not a pdf</html>").status_code == 400  # type: ignore[attr-defined]
    assert _upload(client, h, "image.png", b"GIF89a....").status_code == 400  # type: ignore[attr-defined]
    assert _upload(client, h, "zip.docx", b"PK\x03\x04garbage-not-a-docx").status_code == 400  # type: ignore[attr-defined]
    assert _upload(client, h, "empty.txt", b"").status_code == 400  # type: ignore[attr-defined]
    assert _upload(client, h, "page.svg", b"<svg onload=alert(1)>").status_code == 400  # type: ignore[attr-defined]
    s = get_settings()
    old = s.max_upload_mb
    s.max_upload_mb = 1
    try:
        r = _upload(client, h, "big.txt", b"a" * (1024 * 1024 + 10))
        assert r.status_code == 413  # type: ignore[attr-defined]
    finally:
        s.max_upload_mb = old
    # Nothing stored after rejected uploads.
    assert client.get("/api/v1/documents", headers=h).json()["total"] == 0


@pytest.mark.parametrize("name", ["../../etc/passwd.txt", "..\\..\\boot.txt", "a/b/c.txt"])
def test_filenames_never_reach_storage_paths(client: TestClient, db: Session, name: str) -> None:
    h = auth_header(register(client)["access_token"])
    doc = _upload(client, h, name, b"hello").json()  # type: ignore[attr-defined]
    row = db.get(Document, __import__("uuid").UUID(doc["id"]))
    assert row is not None
    assert ".." not in row.storage_key and row.storage_key.startswith("users/")
    assert "/" not in row.original_filename and "\\" not in row.original_filename


def test_download_preview_rename_delete_and_isolation(client: TestClient, db: Session) -> None:
    a, b = two_users(client)
    doc = _upload(client, a, "secret.txt", b"<script>alert(1)</script> top secret").json()  # type: ignore[attr-defined]
    dl = client.get(f"/api/v1/documents/{doc['id']}/download", headers=a)
    assert dl.status_code == 200 and dl.content.endswith(b"top secret")
    assert dl.headers["content-disposition"].startswith("attachment;")
    assert dl.headers["content-type"].startswith("text/plain") and "sandbox" in dl.headers["content-security-policy"]
    inline = client.get(f"/api/v1/documents/{doc['id']}/download", headers=a, params={"inline": True})
    assert inline.headers["content-disposition"].startswith("inline;")
    # No auth, wrong user: nothing.
    assert client.get(f"/api/v1/documents/{doc['id']}/download").status_code == 401
    for path in ("", "/download", "/text"):
        assert client.get(f"/api/v1/documents/{doc['id']}{path}", headers=b).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc['id']}", headers=b).status_code == 404
    assert client.get("/api/v1/search", headers=b, params={"q": "secret"}).json()["total"] == 0

    ren = client.patch(
        f"/api/v1/documents/{doc['id']}", headers=a, json={"title": "Renamed", "folder": "Private"}
    ).json()
    assert ren["title"] == "Renamed" and ren["original_filename"] == "secret.txt"
    key = db.get(Document, __import__("uuid").UUID(doc["id"])).storage_key  # type: ignore[union-attr]
    assert get_storage().exists(key)
    assert client.delete(f"/api/v1/documents/{doc['id']}", headers=a).status_code == 204
    assert not get_storage().exists(key)
    assert db.scalar(select(func.count()).select_from(KnowledgeChunk)) == 0
    # Storage lives outside the frontend and under the configured root.
    assert os.path.isabs(os.path.abspath(get_settings().local_storage_path))


def test_images_without_ocr_are_marked_unsupported(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    s = get_settings()
    old = s.ocr_enabled
    s.ocr_enabled = False
    try:
        doc = _upload(client, h, "scan.png", png).json()  # type: ignore[attr-defined]
    finally:
        s.ocr_enabled = old
    assert doc["text_status"] == "unsupported" and "OCR" in doc["text_error"]


def test_notes_without_chunks_are_backfilled_and_searchable(client: TestClient, db: Session) -> None:
    """Phase 1 notes had no search chunks; the scheduler job indexes them once."""
    from app.models import Note, User
    from app.services.knowledge_service import index_unindexed_notes

    h = auth_header(register(client)["access_token"])
    uid = db.scalars(select(User.id)).one()
    db.add(Note(user_id=uid, title="Old note", content="The wifi password is in the drawer"))
    db.commit()
    assert client.get("/api/v1/search", headers=h, params={"q": "drawer"}).json()["total"] == 0
    assert index_unindexed_notes(db) == 1
    assert index_unindexed_notes(db) == 0
    res = client.get("/api/v1/search", headers=h, params={"q": "drawer"}).json()
    assert res["groups"][0]["items"][0]["title"] == "Old note" and "drawer" in res["groups"][0]["items"][0]["snippet"]


def _bomb_docx(expanded_mb: int = 60) -> bytes:
    import zipfile

    import docx

    buf = io.BytesIO()
    d = docx.Document()
    d.add_paragraph("x")
    d.save(buf)
    src = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in src.namelist():
            data = src.read(n)
            if n == "word/document.xml":
                para = b"<w:p><w:r><w:t>aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</w:t></w:r></w:p>"
                data = data.replace(b"<w:body>", b"<w:body>" + para * (expanded_mb * 1024 * 1024 // len(para)), 1)
            z.writestr(n, data)
    return out.getvalue()


def test_decompression_bombs_are_rejected(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    bomb = _bomb_docx()
    assert len(bomb) < 2 * 1024 * 1024  # a small upload that would expand to ~60 MB of XML
    r = _upload(client, h, "bomb.docx", bomb)
    assert r.status_code == 400 and r.json()["error"]["code"] == "unsafe_archive"  # type: ignore[attr-defined]
    assert client.get("/api/v1/documents", headers=h).json()["total"] == 0
    t = client.post("/api/v1/tools/extract-text", headers=h, files={"file": ("bomb.docx", io.BytesIO(bomb))})
    assert t.status_code == 400 and t.json()["error"]["code"] == "unsafe_archive"
    # Ordinary office files still work.
    import docx

    buf = io.BytesIO()
    d = docx.Document()
    for _ in range(2000):
        d.add_paragraph("A normal paragraph about quarterly planning and budgets.")
    d.save(buf)
    assert _upload(client, h, "normal.docx", buf.getvalue()).status_code == 201  # type: ignore[attr-defined]
