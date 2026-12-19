"""Calendar events: ranges, recurrence across DST, all-day, exclusions, linked tasks, reminders."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Notification
from app.services.reminder_scanner import scan_event_reminders
from tests.conftest import auth_header, register, two_users


def _range(client: TestClient, h: dict[str, str], start: str, end: str, **kw: object) -> list[dict[str, object]]:
    r = client.get("/api/v1/events", headers=h, params={"start": start, "end": end, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_weekly_event_keeps_wall_clock_time_across_dst(client: TestClient) -> None:
    h = auth_header(register(client, timezone="America/New_York")["access_token"])
    # 09:00 New York on Monday 2027-03-01 (EST, UTC-5). DST starts 2027-03-14.
    ev = client.post(
        "/api/v1/events",
        headers=h,
        json={
            "title": "Team sync",
            "start_at": "2027-03-01T09:00:00-05:00",
            "end_at": "2027-03-01T09:30:00-05:00",
            "recurrence": {"freq": "weekly"},
        },
    )
    assert ev.status_code == 201, ev.text
    assert ev.json()["timezone"] == "America/New_York"
    items = _range(client, h, "2027-03-01T00:00:00Z", "2027-03-29T00:00:00Z", include_tasks=False)
    ny = ZoneInfo("America/New_York")
    local_times = [datetime.fromisoformat(str(i["start"])).astimezone(ny).strftime("%m-%d %H:%M") for i in items]
    assert local_times == ["03-01 09:00", "03-08 09:00", "03-15 09:00", "03-22 09:00"]
    # UTC offset changes after DST: 14:00Z before, 13:00Z after.
    assert str(items[0]["start"]).startswith("2027-03-01T14:00") and str(items[2]["start"]).startswith(
        "2027-03-15T13:00"
    )


def test_all_day_exclusions_tasks_and_update(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    trip = client.post(
        "/api/v1/events",
        headers=h,
        json={"title": "Trip", "all_day": True, "start_date": "2027-05-10", "end_date": "2027-05-12"},
    ).json()
    gym = client.post(
        "/api/v1/events",
        headers=h,
        json={
            "title": "Gym",
            "start_at": "2027-05-10T07:00:00Z",
            "end_at": "2027-05-10T08:00:00Z",
            "recurrence": {"freq": "daily"},
        },
    ).json()
    task = client.post("/api/v1/tasks", headers=h, json={"title": "Pack bags", "due_date": "2027-05-09"}).json()
    items = _range(client, h, "2027-05-09T00:00:00Z", "2027-05-13T00:00:00Z")
    assert [i["title"] for i in items if i["type"] == "event"].count("Gym") == 3
    assert any(i["type"] == "task" and i["title"] == "Pack bags" for i in items)
    assert next(i for i in items if i["title"] == "Trip")["start"] == "2027-05-10"

    # Delete one occurrence of the repeating event.
    assert (
        client.delete(f"/api/v1/events/{gym['id']}", headers=h, params={"occurrence": "2027-05-11"}).status_code == 204
    )
    gyms = [i for i in _range(client, h, "2027-05-09T00:00:00Z", "2027-05-13T00:00:00Z") if i["title"] == "Gym"]
    assert [g["occurrence_date"] for g in gyms] == ["2027-05-10", "2027-05-12"]

    # Link the trip to the task; switch it to a timed event.
    upd = client.patch(
        f"/api/v1/events/{trip['id']}",
        headers=h,
        json={
            "task_id": task["id"],
            "all_day": False,
            "start_at": "2027-05-10T10:00:00Z",
            "end_at": "2027-05-10T11:00:00Z",
        },
    )
    assert upd.status_code == 200 and upd.json()["task_id"] == task["id"] and upd.json()["start_date"] is None

    assert (
        client.post("/api/v1/events", headers=h, json={"title": "x", "start_at": "2027-05-10T10:00:00Z"}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/events",
            headers=h,
            json={"title": "x", "start_at": "2027-05-10T10:00:00Z", "end_at": "2027-05-10T09:00:00Z"},
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/events", headers=h, params={"start": "2027-01-01T00:00:00Z", "end": "2029-01-01T00:00:00Z"}
        ).status_code
        == 400
    )


def test_events_are_isolated_and_task_links_checked(client: TestClient) -> None:
    a, b = two_users(client)
    ev = client.post(
        "/api/v1/events",
        headers=a,
        json={"title": "Private", "start_at": "2027-05-10T07:00:00Z", "end_at": "2027-05-10T08:00:00Z"},
    ).json()
    assert _range(client, b, "2027-05-09T00:00:00Z", "2027-05-12T00:00:00Z") == []
    assert client.patch(f"/api/v1/events/{ev['id']}", headers=b, json={"title": "Mine"}).status_code == 404
    t = client.post("/api/v1/tasks", headers=a, json={"title": "A task"}).json()
    r = client.post(
        "/api/v1/events",
        headers=b,
        json={"title": "x", "start_at": "2027-05-10T07:00:00Z", "end_at": "2027-05-10T08:00:00Z", "task_id": t["id"]},
    )
    assert r.status_code == 400


def test_event_reminders_are_sent_once(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    start = (datetime.now(UTC) + timedelta(minutes=10)).replace(microsecond=0)
    client.post(
        "/api/v1/events",
        headers=h,
        json={
            "title": "Dentist",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
            "reminder_minutes": 15,
            "location": "Clinic",
        },
    )
    client.post(
        "/api/v1/events",
        headers=h,
        json={
            "title": "Later",
            "start_at": (start + timedelta(hours=3)).isoformat(),
            "end_at": (start + timedelta(hours=4)).isoformat(),
            "reminder_minutes": 15,
        },
    )
    assert scan_event_reminders(db) == 1
    assert scan_event_reminders(db) == 0
    n = db.scalars(select(Notification)).one()
    assert n.title == "Dentist" and "Clinic" in (n.body or "") and n.kind == "event"
    up = client.get("/api/v1/events/upcoming", headers=h).json()
    assert [u["title"] for u in up] == ["Dentist", "Later"]
    assert db.scalar(select(func.count()).select_from(Notification)) == 1
