"""Per-endpoint SQL query count and warm latency for the seeded heavy user (in-process).

Usage (from backend/): DATABASE_URL=...lifeos_perf RATE_LIMIT_ENABLED=false REMINDER_SCANNER_ENABLED=false \
    .venv/Scripts/python ../scripts/perf/profile_endpoints.py
"""

import os
import statistics
import sys
import time
from datetime import UTC, datetime, timedelta

sys.path.insert(0, ".")
if "perf" not in os.environ.get("DATABASE_URL", "").rsplit("/", 1)[-1]:
    sys.exit("Use the isolated perf database.")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("REMINDER_SCANNER_ENABLED", "false")
os.environ.setdefault("LOG_LEVEL", "WARNING")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event  # noqa: E402

from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402

counter = {"n": 0}


@event.listens_for(engine, "before_cursor_execute")
def _count(*_: object) -> None:
    counter["n"] += 1


now = datetime.now(UTC)
month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
ENDPOINTS = [
    ("dashboard", "/dashboard/summary", {}),
    ("tasks my_day", "/tasks", {"view": "my_day", "limit": 100}),
    ("tasks open (100)", "/tasks", {"view": "open", "limit": 100}),
    ("tasks search", "/tasks", {"view": "all", "q": "budget", "limit": 50}),
    ("tasks overview", "/tasks/overview", {}),
    ("projects", "/projects", {}),
    ("calendar month", "/events", {"start": month_start.isoformat(), "end": (month_start + timedelta(days=42)).isoformat()}),
    ("events upcoming", "/events/upcoming", {}),
    ("notes (100)", "/notes", {"limit": 100}),
    ("notes folders", "/notes/folders", {}),
    ("documents", "/documents", {"limit": 50}),
    ("search 'python'", "/search", {"q": "python"}),
    ("search 'kubernetes deploy'", "/search", {"q": "kubernetes deploy", "limit": 10}),
    ("finance summary", "/finance/summary", {}),
    ("finance 12 months", "/finance/reports/monthly", {"months": 12}),
    ("finance categories", "/finance/reports/categories", {}),
    ("transactions (100)", "/finance/transactions", {"limit": 100}),
    ("learning overview", "/learning/overview", {}),
    ("career overview", "/career/overview", {}),
    ("briefing daily", "/briefing/daily", {}),
    ("briefing weekly", "/briefing/weekly", {}),
    ("notifications", "/notifications", {}),
    ("unread count", "/notifications/unread-count", {}),
    ("ai status", "/ai/status", {}),
    ("csv tasks", "/data/export/tasks.csv", {}),
    ("full backup (json)", "/data/backup", {}),
]

with TestClient(app) as c:
    tok = c.post("/api/v1/auth/login", json={"email": "perf@example.com", "password": "Secret123"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    print(f"{'endpoint':28} {'status':>6} {'queries':>8} {'median ms':>10} {'max ms':>8} {'KB':>8}")
    for name, path, params in ENDPOINTS:
        c.get("/api/v1" + path, headers=h, params=params)  # warm
        times, size, status = [], 0, 0
        for _ in range(5):
            counter["n"] = 0
            t0 = time.perf_counter()
            r = c.get("/api/v1" + path, headers=h, params=params)
            times.append((time.perf_counter() - t0) * 1000)
            q, size, status = counter["n"], len(r.content), r.status_code
        print(f"{name:28} {status:>6} {q:>8} {statistics.median(times):>10.1f} {max(times):>8.1f} {size / 1024:>8.1f}")
