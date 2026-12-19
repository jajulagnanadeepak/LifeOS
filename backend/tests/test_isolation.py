"""Users can only see and change their own records."""

from fastapi.testclient import TestClient

from tests.conftest import auth_header, register


def _two_users(client: TestClient) -> tuple[dict[str, str], dict[str, str]]:
    a = auth_header(register(client, email="a@example.com")["access_token"])
    client.cookies.clear()
    b = auth_header(register(client, email="b@example.com")["access_token"])
    return a, b


def test_records_are_isolated_between_users(client: TestClient) -> None:
    a, b = _two_users(client)
    created = {
        "tasks": client.post("/api/v1/tasks", headers=a, json={"title": "A's secret task"}).json(),
        "notes": client.post("/api/v1/notes", headers=a, json={"title": "A's secret note", "content": "x"}).json(),
        "reminders": client.post(
            "/api/v1/reminders", headers=a, json={"title": "A's reminder", "remind_at": "2099-01-01T09:00:00Z"}
        ).json(),
        "expenses": client.post(
            "/api/v1/expenses", headers=a, json={"description": "A's coffee", "amount": "3.50"}
        ).json(),
    }
    for kind, rec in created.items():
        assert (
            client.get(
                f"/api/v1/{kind}", headers=b, params={"view": "all"} if kind in ("tasks", "reminders") else None
            ).json()["total"]
            == 0
        )
        assert client.patch(f"/api/v1/{kind}/{rec['id']}", headers=b, json={}).status_code == 404
        assert client.delete(f"/api/v1/{kind}/{rec['id']}", headers=b).status_code == 404
        # Still there for the owner.
        params = {"view": "all"} if kind in ("tasks", "reminders") else None
        assert client.get(f"/api/v1/{kind}", headers=a, params=params).json()["total"] == 1

    assert client.get("/api/v1/search", headers=b, params={"q": "secret"}).json()["total"] == 0
    assert client.get("/api/v1/search", headers=a, params={"q": "secret"}).json()["total"] == 2
    dash_b = client.get("/api/v1/dashboard/summary", headers=b).json()
    assert dash_b["tasks_open_count"] == 0 and dash_b["recent_notes"] == []
    export_b = client.get("/api/v1/users/me/export", headers=b).json()
    assert export_b["tasks"] == [] and export_b["notes"] == []
