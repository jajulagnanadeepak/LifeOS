"""Export, backup and the staged restore workflow (tested in an isolated test database)."""

import io
import json
import zipfile

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document, Note, Task, User
from app.services.storage import get_storage
from tests.conftest import auth_header, register


def _seed(client: TestClient, h: dict[str, str]) -> dict[str, str]:
    p = client.post("/api/v1/projects", headers=h, json={"name": "Garden"}).json()
    t = client.post(
        "/api/v1/tasks", headers=h, json={"title": '=HYPERLINK("evil")', "project_id": p["id"], "tags": ["home"]}
    ).json()
    client.post("/api/v1/notes", headers=h, json={"title": "Seeds", "content": "Tomatoes in March", "folder": "Garden"})
    skill = client.post("/api/v1/learning/skills", headers=h, json={"name": "Botany"}).json()
    client.post("/api/v1/learning/goals", headers=h, json={"title": "Grow food", "skill_id": skill["id"]})
    app_ = client.post("/api/v1/career/applications", headers=h, json={"company": "GreenCo", "role": "Gardener"}).json()
    client.post(
        "/api/v1/career/interviews",
        headers=h,
        json={"application_id": app_["id"], "scheduled_at": "2027-02-01T10:00:00Z"},
    )
    client.post(
        "/api/v1/finance/transactions",
        headers=h,
        json={"description": "Soil", "amount": "12.50", "category": "shopping"},
    )
    client.post("/api/v1/bookmarks", headers=h, json={"url": "https://example.org/garden"})
    client.post(
        "/api/v1/automations",
        headers=h,
        json={
            "name": "Water",
            "trigger_type": "schedule",
            "trigger_config": {"freq": "daily", "time": "07:00"},
            "action_type": "create_notification",
            "action_config": {"title": "Water plants"},
        },
    )
    doc = client.post(
        "/api/v1/documents", headers=h, files={"file": ("plan.txt", io.BytesIO(b"Garden plan details"))}
    ).json()
    return {"project": p["id"], "task": t["id"], "doc": doc["id"]}


def test_csv_export_escapes_formulas(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    _seed(client, h)
    r = client.get("/api/v1/data/export/tasks.csv", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.text.splitlines()
    assert lines[0].startswith("title,") or "title" in lines[0].split(",")
    assert "'=HYPERLINK" in r.text  # neutralised for spreadsheets
    assert client.get("/api/v1/data/export/passwords.csv", headers=h).status_code == 422
    for ds in ("notes", "transactions", "bookmarks", "skills", "practice", "applications", "events", "study_sessions"):
        assert client.get(f"/api/v1/data/export/{ds}.csv", headers=h).status_code == 200


def test_backup_and_restore_into_another_account(client: TestClient, db: Session) -> None:
    a = auth_header(register(client, email="a@example.com")["access_token"])
    ids = _seed(client, a)
    backup = client.get("/api/v1/data/backup", headers=a)
    assert backup.status_code == 200
    data = backup.json()
    assert data["format"] == "lifeos-backup" and data["version"] == 2
    assert len(data["data"]["tasks"]) == 1 and "user_id" not in data["data"]["tasks"][0]
    assert "password_hash" not in backup.text

    zip_resp = client.get("/api/v1/data/backup", headers=a, params={"include_files": True})
    z = zipfile.ZipFile(io.BytesIO(zip_resp.content))
    assert "backup.json" in z.namelist() and f"files/{ids['doc']}" in z.namelist()

    client.cookies.clear()
    b = auth_header(register(client, email="b@example.com")["access_token"])
    prev = client.post(
        "/api/v1/data/restore/preview", headers=b, files={"file": ("backup.zip", io.BytesIO(zip_resp.content))}
    )
    assert prev.status_code == 200, prev.text
    p = prev.json()
    by_name = {d["name"]: d for d in p["preview"]["datasets"]}
    assert by_name["tasks"]["rows"] == 1 and by_name["tasks"]["conflicts_other_account"] == 1
    assert p["preview"]["same_account"] is False and p["preview"]["files_included"] == 1
    # Nothing imported before confirmation.
    assert client.get("/api/v1/tasks", headers=b, params={"view": "all"}).json()["total"] == 0

    res = client.post(
        f"/api/v1/data/restore/{p['job_id']}/confirm", headers=b, json={"strategy": "skip_existing"}
    ).json()
    assert res["totals"]["inserted"] >= 11 and res["datasets"]["tasks"]["inserted"] == 1
    # A's rows are untouched; B got copies with new ids and remapped foreign keys.
    b_tasks = client.get("/api/v1/tasks", headers=b, params={"view": "all"}).json()["items"]
    b_projects = client.get("/api/v1/projects", headers=b).json()
    assert b_tasks[0]["id"] != ids["task"] and b_tasks[0]["project_id"] == b_projects[0]["id"] != ids["project"]
    assert client.get("/api/v1/tasks", headers=a, params={"view": "all"}).json()["items"][0]["id"] == ids["task"]
    b_docs = client.get("/api/v1/documents", headers=b).json()["items"]
    dl = client.get(f"/api/v1/documents/{b_docs[0]['id']}/download", headers=b)
    assert dl.content == b"Garden plan details"
    assert client.get("/api/v1/career/interviews", headers=b).json()["total"] == 1
    assert client.get("/api/v1/automations", headers=b).json()[0]["next_run_at"] is not None
    # Restored notes are searchable; a finished job can't be replayed.
    assert client.get("/api/v1/search", headers=b, params={"q": "tomatoes"}).json()["total"] == 1
    assert client.post(f"/api/v1/data/restore/{p['job_id']}/confirm", headers=b, json={}).status_code == 400


def test_restore_into_same_account_never_overwrites(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    ids = _seed(client, h)
    raw = client.get("/api/v1/data/backup", headers=h).content
    client.patch(f"/api/v1/tasks/{ids['task']}", headers=h, json={"title": "Edited after backup"})

    job = client.post("/api/v1/data/restore/preview", headers=h, files={"file": ("b.json", io.BytesIO(raw))}).json()
    assert job["preview"]["same_account"] is True and job["preview"]["already_present"] >= 10
    res = client.post(
        f"/api/v1/data/restore/{job['job_id']}/confirm", headers=h, json={"strategy": "skip_existing"}
    ).json()
    assert res["totals"]["inserted"] == 0 and res["totals"]["skipped_existing"] >= 10
    assert client.get(f"/api/v1/tasks/{ids['task']}", headers=h).json()["title"] == "Edited after backup"

    job2 = client.post("/api/v1/data/restore/preview", headers=h, files={"file": ("b.json", io.BytesIO(raw))}).json()
    res2 = client.post(
        f"/api/v1/data/restore/{job2['job_id']}/confirm", headers=h, json={"strategy": "import_as_copies"}
    ).json()
    assert (
        res2["datasets"]["tasks"]["inserted"] == 1 and res2["datasets"]["documents"]["skipped_invalid"] == 1
    )  # JSON has no files
    assert db.scalar(select(func.count()).select_from(Task)) == 2
    titles = sorted(db.scalars(select(Task.title)).all())
    assert titles == ['=HYPERLINK("evil")', "Edited after backup"]


def test_restore_validation_and_preferences(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    bad = [
        (b"not json", "isn't valid JSON"),
        (json.dumps({"hello": "world"}).encode(), "isn't a LifeOS backup"),
        (json.dumps({"format": "lifeos-backup", "version": 99, "data": {}}).encode(), "newer version"),
        (
            json.dumps(
                {"format": "lifeos-backup", "version": 2, "data": {"tasks": [{"id": "not-a-uuid", "title": "x"}]}}
            ).encode(),
            "failed validation",
        ),
        (
            json.dumps(
                {
                    "format": "lifeos-backup",
                    "version": 2,
                    "data": {"tasks": [{"id": "6f0c3f1e-8d7a-4a39-9d52-0f6c1b7c2a10"}]},
                }
            ).encode(),
            "failed validation",
        ),
    ]
    for raw, msg in bad:
        r = client.post("/api/v1/data/restore/preview", headers=h, files={"file": ("x.json", io.BytesIO(raw))})
        assert r.status_code == 400 and msg in r.json()["error"]["message"], r.text
    good = {
        "format": "lifeos-backup",
        "version": 2,
        "preferences": {"theme": "dark", "default_currency": "EUR"},
        "data": {
            "notes": [
                {
                    "id": "6f0c3f1e-8d7a-4a39-9d52-0f6c1b7c2a10",
                    "title": "Imported",
                    "kind": "note",
                    "content": "",
                    "tags": [],
                }
            ],
            "unknown_table": [],
        },
    }
    job = client.post(
        "/api/v1/data/restore/preview", headers=h, files={"file": ("x.json", io.BytesIO(json.dumps(good).encode()))}
    ).json()
    assert any("unknown_table" in w for w in job["preview"]["warnings"])
    res = client.post(
        f"/api/v1/data/restore/{job['job_id']}/confirm", headers=h, json={"restore_preferences": True}
    ).json()
    assert res["preferences_restored"] is True
    assert client.get("/api/v1/users/me/preferences", headers=h).json()["default_currency"] == "EUR"
    job3 = client.post(
        "/api/v1/data/restore/preview", headers=h, files={"file": ("x.json", io.BytesIO(json.dumps(good).encode()))}
    ).json()
    assert client.delete(f"/api/v1/data/restore/{job3['job_id']}", headers=h).status_code == 204


def test_phase1_export_can_be_restored(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    client.post("/api/v1/tasks", headers=h, json={"title": "Old task"})
    client.post("/api/v1/expenses", headers=h, json={"description": "Old expense", "amount": "3"})
    export = client.get("/api/v1/users/me/export", headers=h).content
    client.cookies.clear()
    h2 = auth_header(register(client, email="new@example.com")["access_token"])
    job = client.post("/api/v1/data/restore/preview", headers=h2, files={"file": ("e.json", io.BytesIO(export))}).json()
    res = client.post(f"/api/v1/data/restore/{job['job_id']}/confirm", headers=h2, json={}).json()
    assert res["datasets"]["tasks"]["inserted"] == 1 and res["datasets"]["transactions"]["inserted"] == 1


def test_account_deletion_removes_data_and_files(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    ids = _seed(client, h)
    key = db.get(Document, __import__("uuid").UUID(ids["doc"])).storage_key  # type: ignore[union-attr]
    assert (
        client.request(
            "DELETE", "/api/v1/users/me", headers=h, json={"password": "wrong1234", "confirm": "DELETE"}
        ).status_code
        == 400
    )
    assert (
        client.request(
            "DELETE", "/api/v1/users/me", headers=h, json={"password": "Secret123", "confirm": "nope"}
        ).status_code
        == 422
    )
    assert (
        client.request(
            "DELETE", "/api/v1/users/me", headers=h, json={"password": "Secret123", "confirm": "DELETE"}
        ).status_code
        == 204
    )
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.scalar(select(func.count()).select_from(Note)) == 0
    assert not get_storage().exists(key)
    assert client.get("/api/v1/users/me", headers=h).status_code == 401
