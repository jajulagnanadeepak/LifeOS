from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from tests.conftest import auth_header, register


def test_register_creates_user_with_hashed_password(client: TestClient, db: Session) -> None:
    body = register(client, timezone="Asia/Calcutta")  # legacy alias must resolve
    assert body["user"]["email"] == "ada@example.com"
    assert body["access_token"]
    assert "lifeos_refresh" in client.cookies
    user = db.scalar(select(User))
    assert user is not None
    assert user.password_hash != "Secret123" and user.password_hash.startswith("$argon2id$")
    assert user.preferences.timezone == "Asia/Calcutta"
    assert user.settings.notify_in_app is True


def test_register_duplicate_email_case_insensitive(client: TestClient) -> None:
    register(client)
    r = client.post(
        "/api/v1/auth/register", json={"email": "ADA@example.com", "password": "Secret123", "full_name": "X"}
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


def test_register_rejects_weak_password(client: TestClient) -> None:
    r = client.post("/api/v1/auth/register", json={"email": "a@b.co", "password": "short", "full_name": "A"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_login_success_and_failure(client: TestClient, db: Session) -> None:
    register(client)
    client.cookies.clear()
    ok = client.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "Secret123"})
    assert ok.status_code == 200
    me = client.get("/api/v1/users/me", headers=auth_header(ok.json()["access_token"]))
    assert me.status_code == 200 and me.json()["full_name"] == "Ada Lovelace"

    bad = client.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "Wrong1234"})
    assert bad.status_code == 401
    unknown = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "Wrong1234"})
    assert unknown.status_code == 401
    actions = [a.action for a in db.scalars(select(AuditLog)).all()]
    assert "auth.login" in actions and "auth.login_failed" in actions


def test_unauthorized_access_is_rejected(client: TestClient) -> None:
    for path in ("/api/v1/users/me", "/api/v1/tasks", "/api/v1/dashboard/summary", "/api/v1/search?q=x"):
        assert client.get(path).status_code == 401
    assert client.get("/api/v1/users/me", headers=auth_header("not-a-jwt")).status_code == 401


def test_refresh_rotates_and_detects_reuse(client: TestClient) -> None:
    register(client)
    old = client.cookies.get("lifeos_refresh")
    r1 = client.post("/api/v1/auth/refresh")
    assert r1.status_code == 200
    new = client.cookies.get("lifeos_refresh")
    assert new and new != old

    # Replaying the rotated token revokes the whole session family.
    client.cookies.set("lifeos_refresh", old or "", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    client.cookies.clear()
    client.cookies.set("lifeos_refresh", new or "", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    register(client)
    token = client.cookies.get("lifeos_refresh")
    assert client.post("/api/v1/auth/logout").status_code == 200
    client.cookies.set("lifeos_refresh", token or "", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_change_password(client: TestClient) -> None:
    token = register(client)["access_token"]
    h = auth_header(token)
    wrong = client.post(
        "/api/v1/auth/change-password", headers=h, json={"current_password": "nope", "new_password": "NewSecret9"}
    )
    assert wrong.status_code == 400
    ok = client.post(
        "/api/v1/auth/change-password", headers=h, json={"current_password": "Secret123", "new_password": "NewSecret9"}
    )
    assert ok.status_code == 200
    client.cookies.clear()
    assert (
        client.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "Secret123"}).status_code == 401
    )
    assert (
        client.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "NewSecret9"}).status_code
        == 200
    )


def test_password_reset_flow(client: TestClient, db: Session) -> None:
    from app.services.auth_service import AuthService

    register(client)
    # Unknown emails get the same response.
    r = client.post("/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"})
    assert r.status_code == 202
    raw = AuthService(db).request_password_reset("ada@example.com", None)
    assert raw
    ok = client.post("/api/v1/auth/password-reset/confirm", json={"token": raw, "new_password": "Reset1234"})
    assert ok.status_code == 200
    again = client.post("/api/v1/auth/password-reset/confirm", json={"token": raw, "new_password": "Reset5678"})
    assert again.status_code == 400
    assert (
        client.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "Reset1234"}).status_code == 200
    )
