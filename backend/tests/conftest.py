"""Tests run against a real PostgreSQL database (TEST_DATABASE_URL), migrated with Alembic."""

import os
import tempfile

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://lifeos:lifeos@localhost:5432/lifeos_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["ENVIRONMENT"] = "test"
os.environ["REMINDER_SCANNER_ENABLED"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["RATE_LIMIT_ENABLED"] = "false"
# Deterministic tests never call a real AI provider. A real Groq key, if present, is kept aside
# for the opt-in live test (tests/test_groq_live.py) and removed from the app's environment.
if os.environ.get("GROQ_API_KEY") and not os.environ.get("LIFEOS_LIVE_GROQ_API_KEY"):
    os.environ["LIFEOS_LIVE_GROQ_API_KEY"] = os.environ["GROQ_API_KEY"]
os.environ["AI_PROVIDER"] = "groq"
os.environ["GROQ_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["EMBEDDING_PROVIDER"] = "auto"
os.environ["SMTP_HOST"] = ""
os.environ["LOCAL_STORAGE_PATH"] = tempfile.mkdtemp(prefix="lifeos-test-storage-")

import hashlib  # noqa: E402
import math  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from typing import Any  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.rate_limit import limiter  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ai.provider import AIResult, ChatMessage, set_ai_provider  # noqa: E402
from app.services.email import OutgoingEmail, SmtpEmailSender, set_email_sender  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_db() -> Iterator[None]:
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "migrations"))
    cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables() -> Iterator[None]:
    yield
    names = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    limiter.reset()
    set_ai_provider(None)
    set_email_sender(SmtpEmailSender())


@pytest.fixture
def db() -> Iterator[Session]:
    with SessionLocal() as s:
        yield s


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def register(
    client: TestClient, email: str = "ada@example.com", password: str = "Secret123", **extra: Any
) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Ada Lovelace", **extra},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def two_users(client: TestClient) -> tuple[dict[str, str], dict[str, str]]:
    a = auth_header(register(client, email="a@example.com")["access_token"])
    client.cookies.clear()
    b = auth_header(register(client, email="b@example.com")["access_token"])
    client.cookies.clear()
    return a, b


# ----------------------------------------------------------------- test doubles
class FakeAI:
    """Deterministic stand-in for the provider in tests only (never used by the app itself)."""

    name = "fake"
    model = "fake-model"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.replies: list[str] = []
        self.fail: Exception | None = None

    def is_configured(self) -> bool:
        return True

    def _next(self, messages: list[ChatMessage], system: str | None, **kw: Any) -> str:
        self.calls.append({"messages": messages, "system": system, **kw})
        if self.fail:
            raise self.fail
        return self.replies.pop(0) if self.replies else f"Echo: {messages[-1].content[-80:]}"

    def generate(self, messages: list[ChatMessage], *, system: str | None = None, **kw: Any) -> AIResult:
        return AIResult(text=self._next(messages, system, **kw), model=self.model, input_tokens=11, output_tokens=7)

    def stream(self, messages: list[ChatMessage], *, system: str | None = None, **kw: Any) -> Iterator[str | AIResult]:
        text_ = self._next(messages, system, **kw)
        for i in range(0, len(text_), 8):
            yield text_[i : i + 8]
        yield AIResult(text=text_, model=self.model, input_tokens=11, output_tokens=7)

    def embed(self, texts: list[str], task: str = "document") -> list[list[float]]:
        """Bag-of-words hashing into 768 dims: similar texts get similar vectors."""
        out = []
        for t in texts:
            v = [0.0] * 768
            for w in t.lower().split():
                w = "".join(c for c in w if c.isalnum())
                if w:
                    v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 768] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out


@pytest.fixture
def fake_ai() -> Iterator[FakeAI]:
    fake = FakeAI()
    set_ai_provider(fake)  # type: ignore[arg-type]
    yield fake
    set_ai_provider(None)


class FakeEmail:
    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []
        self.fail = False

    def is_configured(self) -> bool:
        return True

    def send(self, message: OutgoingEmail) -> None:
        if self.fail:
            raise ConnectionError("SMTP server unavailable")
        self.sent.append(message)


@pytest.fixture
def fake_email() -> Iterator[FakeEmail]:
    fake = FakeEmail()
    set_email_sender(fake)
    yield fake
    set_email_sender(SmtpEmailSender())


def make_pdf(text_: str) -> bytes:
    """A minimal valid one-page PDF with extractable text."""
    content = f"BT /F1 12 Tf 72 720 Td ({text_}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out
