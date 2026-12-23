"""Concurrent load test against an ISOLATED LifeOS API (seeded with scripts/perf/seed.py).

Usage: python scripts/perf/load_test.py --base http://localhost:8003/api/v1 --users 40 --seconds 60
Each virtual user logs in (10 share the heavy account, the rest use light accounts) and loops over
a weighted mix of reads and writes with a short think time. Reports throughput, latency
percentiles per endpoint and errors.
"""

import argparse
import asyncio
import random
import statistics
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import httpx

MIX = [  # (name, weight)
    ("dashboard", 14),
    ("tasks_my_day", 14),
    ("task_overview", 8),
    ("search", 12),
    ("calendar_week", 8),
    ("notes", 8),
    ("finance_summary", 6),
    ("briefing", 6),
    ("notifications_count", 14),
    ("create_task", 6),
    ("complete_task", 4),
]
NAMES = [m[0] for m in MIX]
WEIGHTS = [m[1] for m in MIX]
TERMS = ["python", "budget", "meeting report", "kubernetes", "travel", "review design", "invoice", "health"]

lat: dict[str, list[float]] = defaultdict(list)
errors: dict[str, int] = defaultdict(int)
statuses: dict[int, int] = defaultdict(int)


async def user(client: httpx.AsyncClient, email: str, deadline: float) -> None:
    r = await client.post("/auth/login", json={"email": email, "password": "Secret123"})
    if r.status_code != 200:
        errors["login"] += 1
        return
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    created: list[str] = []
    while time.perf_counter() < deadline:
        op = random.choices(NAMES, WEIGHTS)[0]
        now = datetime.now(UTC)
        t0 = time.perf_counter()
        try:
            if op == "dashboard":
                r = await client.get("/dashboard/summary", headers=h)
            elif op == "tasks_my_day":
                r = await client.get("/tasks", headers=h, params={"view": "my_day", "limit": 100})
            elif op == "task_overview":
                r = await client.get("/tasks/overview", headers=h)
            elif op == "search":
                r = await client.get("/search", headers=h, params={"q": random.choice(TERMS)})
            elif op == "calendar_week":
                r = await client.get("/events", headers=h, params={"start": now.isoformat(), "end": (now + timedelta(days=7)).isoformat()})
            elif op == "notes":
                r = await client.get("/notes", headers=h, params={"limit": 50})
            elif op == "finance_summary":
                r = await client.get("/finance/summary", headers=h)
            elif op == "briefing":
                r = await client.get("/briefing/daily", headers=h)
            elif op == "notifications_count":
                r = await client.get("/notifications/unread-count", headers=h)
            elif op == "create_task":
                r = await client.post("/tasks", headers=h, json={"title": f"Load task {random.randint(1, 10**6)}", "due_date": now.date().isoformat()})
                if r.status_code == 201:
                    created.append(r.json()["id"])
            else:  # complete_task
                if not created:
                    continue
                r = await client.patch(f"/tasks/{created.pop()}", headers=h, json={"status": "completed"})
        except httpx.HTTPError as exc:
            errors[op] += 1
            errors[f"  {op}:{type(exc).__name__}"] += 1
            continue
        lat[op].append((time.perf_counter() - t0) * 1000)
        statuses[r.status_code] += 1
        if r.status_code >= 400:
            errors[op] += 1
        await asyncio.sleep(random.uniform(0.2, 0.8))  # think time


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))]


async def main(base: str, users: int, seconds: int) -> None:
    limits = httpx.Limits(max_connections=users + 10, max_keepalive_connections=users + 10)
    async with httpx.AsyncClient(base_url=base, timeout=30, limits=limits) as client:
        deadline = time.perf_counter() + seconds
        emails = ["perf@example.com" if i < 10 else f"light{i % 20}@example.com" for i in range(users)]
        t0 = time.perf_counter()
        await asyncio.gather(*(user(client, e, deadline) for e in emails))
        elapsed = time.perf_counter() - t0
    total = sum(len(v) for v in lat.values())
    print(f"\n{users} virtual users, {elapsed:.0f}s, {total} requests, {total / elapsed:.1f} req/s, errors {sum(errors.values())}, statuses {dict(statuses)}")
    print(f"{'operation':22} {'n':>6} {'p50 ms':>8} {'p95 ms':>8} {'p99 ms':>8} {'max ms':>8} {'err':>5}")
    for op in NAMES:
        v = lat.get(op, [])
        if v:
            print(f"{op:22} {len(v):>6} {statistics.median(v):>8.1f} {pct(v, 95):>8.1f} {pct(v, 99):>8.1f} {max(v):>8.1f} {errors.get(op, 0):>5}")
    for k, v in errors.items():
        if k.startswith("  "):
            print(f"exception {k.strip()} x{v}")
    allv = [x for v in lat.values() for x in v]
    print(f"{'ALL':22} {len(allv):>6} {statistics.median(allv):>8.1f} {pct(allv, 95):>8.1f} {pct(allv, 99):>8.1f} {max(allv):>8.1f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8003/api/v1")
    ap.add_argument("--users", type=int, default=40)
    ap.add_argument("--seconds", type=int, default=60)
    a = ap.parse_args()
    asyncio.run(main(a.base, a.users, a.seconds))
