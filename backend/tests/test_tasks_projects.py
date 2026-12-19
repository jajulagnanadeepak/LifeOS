"""Tasks v2 (views, filters, statuses, duplicate) and projects."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from tests.conftest import auth_header, register, two_users


def _today() -> date:
    from datetime import datetime

    return datetime.now(ZoneInfo("UTC")).date()


def test_views_filters_and_sorting(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    today = _today()
    mk = lambda **kw: client.post("/api/v1/tasks", headers=h, json=kw).json()  # noqa: E731
    mk(title="Due today", due_date=today.isoformat(), priority="low", category="work", tags=["focus"])
    mk(title="Overdue", due_date=(today - timedelta(days=1)).isoformat(), priority="high")
    mk(title="Next week", due_date=(today + timedelta(days=5)).isoformat())
    mk(title="Important someday", priority="high")
    archived = mk(title="Old", status="archived")

    def titles(**params: object) -> list[str]:
        return [t["title"] for t in client.get("/api/v1/tasks", headers=h, params=params).json()["items"]]

    assert titles(view="my_day") == ["Overdue", "Due today"]
    assert titles(view="upcoming") == ["Next week"]
    assert set(titles(view="important")) == {"Overdue", "Important someday"}
    assert titles(view="archived") == ["Old"]
    assert titles(view="open", category="work") == ["Due today"]
    assert titles(view="open", tag="focus") == ["Due today"]
    assert titles(view="open", q="week") == ["Next week"]
    assert titles(view="open", sort="priority")[0] in ("Overdue", "Important someday")
    assert titles(view="open", sort="title") == sorted(
        ["Due today", "Overdue", "Next week", "Important someday"], key=str.lower
    )
    assert archived["status"] == "archived" and archived["completed_at"] is None

    ov = client.get("/api/v1/tasks/overview", headers=h).json()
    assert ov["due_today"] == 1 and ov["overdue"] == 1 and ov["important"] == 2
    assert ov["upcoming_week"] == [{"date": (today + timedelta(days=5)).isoformat(), "count": 1}]
    assert client.get("/api/v1/tasks/categories", headers=h).json() == ["work"]


def test_status_transitions_duplicate_and_reopen(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    t = client.post("/api/v1/tasks", headers=h, json={"title": "Write report", "due_time": "14:30"}).json()
    assert t["status"] == "not_started" and t["due_time"] == "14:30:00"
    t = client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"status": "in_progress"}).json()
    assert t["status"] == "in_progress" and t["completed_at"] is None
    t = client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"status": "completed"}).json()
    assert t["completed_at"] is not None
    t = client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"status": "not_started"}).json()
    assert t["completed_at"] is None
    dup = client.post(f"/api/v1/tasks/{t['id']}/duplicate", headers=h)
    assert dup.status_code == 201 and dup.json()["title"] == "Write report (copy)" and dup.json()["id"] != t["id"]
    assert client.patch(f"/api/v1/tasks/{t['id']}", headers=h, json={"status": "bogus"}).status_code == 422


def test_projects_progress_and_ownership(client: TestClient) -> None:
    a, b = two_users(client)
    p = client.post("/api/v1/projects", headers=a, json={"name": "Website", "deadline": "2027-02-01"}).json()
    t1 = client.post("/api/v1/tasks", headers=a, json={"title": "Design", "project_id": p["id"]}).json()
    client.post("/api/v1/tasks", headers=a, json={"title": "Build", "project_id": p["id"]})
    client.patch(f"/api/v1/tasks/{t1['id']}", headers=a, json={"completed": True})
    got = client.get(f"/api/v1/projects/{p['id']}", headers=a).json()
    assert got["task_count"] == 2 and got["completed_count"] == 1
    assert client.get("/api/v1/tasks", headers=a, params={"project_id": p["id"], "view": "all"}).json()["total"] == 2

    # B can neither see A's project nor attach a task to it.
    assert client.get(f"/api/v1/projects/{p['id']}", headers=b).status_code == 404
    r = client.post("/api/v1/tasks", headers=b, json={"title": "Sneaky", "project_id": p["id"]})
    assert r.status_code == 400 and "project" in r.json()["error"]["message"]
    assert client.get("/api/v1/projects", headers=b).json() == []

    # Deleting a project keeps its tasks.
    assert client.delete(f"/api/v1/projects/{p['id']}", headers=a).status_code == 204
    tasks = client.get("/api/v1/tasks", headers=a, params={"view": "all"}).json()["items"]
    assert len(tasks) == 2 and all(t["project_id"] is None for t in tasks)


def test_focus_sessions_complete_task_and_stats(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    t = client.post("/api/v1/tasks", headers=h, json={"title": "Deep work"}).json()
    from datetime import UTC, datetime

    end = datetime.now(UTC)
    start = end - timedelta(minutes=25)
    r = client.post(
        "/api/v1/focus/sessions",
        headers=h,
        json={
            "task_id": t["id"],
            "started_at": start.isoformat(),
            "ended_at": end.isoformat(),
            "planned_minutes": 25,
            "complete_task": True,
        },
    )
    assert r.status_code == 201 and r.json()["duration_seconds"] == 1500
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=h).json()["status"] == "completed"
    stats = client.get("/api/v1/focus/stats", headers=h).json()
    assert stats["today_minutes"] == 25 and stats["today_sessions"] == 1 and stats["streak_days"] == 1
    bad = client.post(
        "/api/v1/focus/sessions",
        headers=h,
        json={"started_at": end.isoformat(), "ended_at": start.isoformat(), "planned_minutes": 25},
    )
    assert bad.status_code == 422
