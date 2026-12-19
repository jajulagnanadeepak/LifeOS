"""Cross-cutting security checks."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import auth_header, register, two_users


def test_login_is_rate_limited(client: TestClient) -> None:
    s = get_settings()
    s.rate_limit_enabled = True
    try:
        register(client)
        codes = [
            client.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "Wrong1234"}).status_code
            for _ in range(12)
        ]
        assert codes[0] == 401 and codes[-1] == 429
    finally:
        s.rate_limit_enabled = False


def test_security_headers_and_no_store(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"


def test_every_new_collection_requires_auth(client: TestClient) -> None:
    for path in (
        "/api/v1/projects",
        "/api/v1/events/upcoming",
        "/api/v1/bookmarks",
        "/api/v1/documents",
        "/api/v1/learning/overview",
        "/api/v1/career/overview",
        "/api/v1/finance/summary",
        "/api/v1/ai/conversations",
        "/api/v1/automations",
        "/api/v1/briefing/daily",
        "/api/v1/data/backup",
        "/api/v1/system/capabilities",
    ):
        assert client.get(path).status_code == 401, path


def test_cross_user_ids_return_404_everywhere(client: TestClient) -> None:
    a, b = two_users(client)
    created = {
        "/api/v1/learning/skills": client.post("/api/v1/learning/skills", headers=a, json={"name": "Go"}).json()["id"],
        "/api/v1/career/questions": client.post(
            "/api/v1/career/questions", headers=a, json={"question": "Why?"}
        ).json()["id"],
        "/api/v1/finance/subscriptions": client.post(
            "/api/v1/finance/subscriptions",
            headers=a,
            json={"name": "TV", "amount": "5", "next_payment_date": "2027-01-01"},
        ).json()["id"],
        "/api/v1/automations": client.post(
            "/api/v1/automations",
            headers=a,
            json={
                "name": "x",
                "trigger_type": "manual",
                "action_type": "create_notification",
                "action_config": {"title": "t"},
            },
        ).json()["id"],
        "/api/v1/ai/conversations": client.post("/api/v1/ai/conversations", headers=a, json={}).json()["id"],
    }
    for base, rid in created.items():
        assert client.patch(f"{base}/{rid}", headers=b, json={}).status_code == 404, base
        assert client.delete(f"{base}/{rid}", headers=b).status_code == 404, base
    assert client.post(f"/api/v1/automations/{created['/api/v1/automations']}/run", headers=b).status_code == 404


def test_capabilities_never_expose_secrets(client: TestClient) -> None:
    s = get_settings()
    s.gemini_api_key = "AIza-very-secret-key"
    try:
        h = auth_header(register(client)["access_token"])
        for path in ("/api/v1/system/capabilities", "/api/v1/system/ai-status", "/api/v1/ai/status"):
            assert "AIza-very-secret-key" not in client.get(path, headers=h).text
    finally:
        s.gemini_api_key = None
