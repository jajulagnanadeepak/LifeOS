"""Cross-cutting security checks."""

from typing import Any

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


def test_forged_expired_and_wrong_type_tokens_are_rejected(client: TestClient) -> None:
    import base64
    import json
    from datetime import UTC, datetime, timedelta

    import jwt

    data = register(client)
    good = data["access_token"]
    user_id = data["user"]["id"]
    assert client.get("/api/v1/users/me", headers=auth_header(good)).status_code == 200

    def b64(obj: dict[str, object]) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

    none_alg = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64({'sub': user_id, 'type': 'access', 'exp': 9999999999})}."
    tampered = good[:-4] + ("AAAA" if not good.endswith("AAAA") else "BBBB")
    wrong_key = jwt.encode(
        {"sub": user_id, "type": "access", "exp": datetime.now(UTC) + timedelta(minutes=5)}, "x" * 40, algorithm="HS256"
    )
    s = get_settings()
    expired = jwt.encode(
        {"sub": user_id, "type": "access", "exp": datetime.now(UTC) - timedelta(seconds=1)},
        s.secret_key,
        algorithm="HS256",
    )
    wrong_type = jwt.encode(
        {"sub": user_id, "type": "refresh", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        s.secret_key,
        algorithm="HS256",
    )
    for token in (none_alg, tampered, wrong_key, expired, wrong_type, "garbage"):
        assert client.get("/api/v1/users/me", headers=auth_header(token)).status_code == 401, token[:20]
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Basic {good}"}).status_code == 401


def test_cors_rejects_unknown_origins(client: TestClient) -> None:
    allowed = get_settings().cors_origins[0]
    ok = client.options("/api/v1/auth/login", headers={"Origin": allowed, "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == allowed
    bad = client.options(
        "/api/v1/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in bad.headers
    r = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_sql_injection_attempts_are_inert(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    client.post("/api/v1/tasks", headers=h, json={"title": "Normal task"})
    for q in ("' OR 1=1 --", "%' OR '1'='1", "'); DROP TABLE tasks; --", "\\", "a&b|c!d:*"):
        assert client.get("/api/v1/search", headers=h, params={"q": q}).status_code == 200
        assert client.get("/api/v1/tasks", headers=h, params={"view": "all", "q": q}).json()["total"] == 0
    assert client.get("/api/v1/tasks", headers=h, params={"view": "all"}).json()["total"] == 1


def test_env_file_location_does_not_depend_on_working_directory(tmp_path: Any, monkeypatch: Any) -> None:
    """Regression: `.env` used to be read from the CWD, so starting the API from backend/ silently
    fell back to localhost:5432 (a different PostgreSQL) and failed authentication."""
    from pathlib import Path

    from app.core import config

    repo_root = Path(config.__file__).resolve().parents[3]
    assert (repo_root / ".env", repo_root / "backend" / ".env") == config.ENV_FILES
    assert config.Settings.model_config["env_file"] == config.ENV_FILES
    (tmp_path / ".env").write_text("APP_NAME=from-cwd\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert config.Settings().app_name != "from-cwd"  # a stray .env in the CWD is not picked up


def test_hosted_postgres_urls_use_psycopg3() -> None:
    # Render (and Heroku-style hosts) provide postgres:// or postgresql:// URLs; only psycopg 3 is
    # installed, so the driver must be named explicitly or the app fails to start.
    from app.core.config import Settings

    expected = "postgresql+psycopg://u:p@db.internal:5432/lifeos"
    for url in (
        "postgres://u:p@db.internal:5432/lifeos",
        "postgresql://u:p@db.internal:5432/lifeos",
        " postgresql://u:p@db.internal:5432/lifeos ",
        expected,
    ):
        assert Settings(database_url=url).database_url == expected


def test_default_secret_key_refused_on_render_even_without_production_mode(monkeypatch: Any) -> None:
    # ENVIRONMENT forgotten on Render must not leave tokens signed with the public default key.
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("SECRET_KEY", "")
    monkeypatch.setenv("LIFEOS_SECRETS_DIR", "/nonexistent")
    get_settings.cache_clear()
    try:
        try:
            get_settings()
        except RuntimeError as exc:
            assert "SECRET_KEY" in str(exc)
        else:
            raise AssertionError("default SECRET_KEY accepted on Render")
        monkeypatch.setenv("SECRET_KEY", "x" * 48)
        get_settings.cache_clear()
        assert get_settings().secret_key == "x" * 48
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
