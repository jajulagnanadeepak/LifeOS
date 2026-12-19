"""Learning, career and finance modules."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Notification, StudySession, Subscription
from app.services.finance_service import scan_subscriptions
from app.services.learning_service import scan_career_reminders, scan_study_reminders
from tests.conftest import auth_header, register, two_users


def test_learning_flow_with_revisions_and_overview(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    skill = client.post(
        "/api/v1/learning/skills",
        headers=h,
        json={
            "name": "SQL",
            "current_level": 2,
            "target_level": 6,
            "resources": [{"title": "Docs", "url": "https://www.postgresql.org/docs/"}],
        },
    ).json()
    assert skill["resources"][0]["title"] == "Docs"
    goal = client.post(
        "/api/v1/learning/goals", headers=h, json={"title": "Master joins", "skill_id": skill["id"]}
    ).json()
    plan = client.post(
        "/api/v1/learning/plans",
        headers=h,
        json={
            "title": "SQL in 2 weeks",
            "skill_id": skill["id"],
            "goal_id": goal["id"],
            "sessions": [
                {"title": "Joins", "scheduled_at": "2027-01-04T18:00:00Z", "duration_minutes": 60},
                {"title": "Window functions", "duration_minutes": 45},
            ],
        },
    ).json()
    assert plan["session_count"] == 2 and plan["completed_sessions"] == 0
    sessions = client.get("/api/v1/learning/sessions", headers=h, params={"plan_id": plan["id"]}).json()["items"]
    joins = next(s for s in sessions if s["title"] == "Joins")
    assert joins["skill_id"] == skill["id"]

    done = client.post(
        f"/api/v1/learning/sessions/{joins['id']}/complete",
        headers=h,
        json={"actual_minutes": 50, "schedule_revisions": True},
    ).json()
    assert done[0]["completed_at"] and [s["title"] for s in done[1:]] == ["Revise: Joins"] * 3
    # Idempotent: no extra revisions.
    client.post(f"/api/v1/learning/sessions/{joins['id']}/complete", headers=h, json={"schedule_revisions": True})
    assert db.scalar(select(func.count()).where(StudySession.is_revision.is_(True))) == 3
    rev_dates = sorted(
        s.scheduled_at.date()
        for s in db.scalars(select(StudySession).where(StudySession.is_revision.is_(True))).all()
        if s.scheduled_at
    )
    assert rev_dates == [date(2027, 1, 5), date(2027, 1, 7), date(2027, 1, 11)]

    client.post(
        "/api/v1/learning/practice",
        headers=h,
        json={
            "title": "LeetCode 175",
            "topic": "joins",
            "skill_id": skill["id"],
            "difficulty": "easy",
            "time_spent_minutes": 15,
            "mistakes": "Forgot LEFT JOIN",
        },
    )
    ov = client.get("/api/v1/learning/overview", headers=h).json()
    assert ov["week_practice"] == 1 and ov["streak_days"] >= 1 and ov["skills"][0]["name"] == "SQL"
    assert {h_["type"] for h_ in ov["recent_history"]} == {"session", "practice"}
    g = client.patch(f"/api/v1/learning/goals/{goal['id']}", headers=h, json={"status": "completed"}).json()
    assert g["completed_at"] and g["progress"] == 100
    assert client.get("/api/v1/learning/plans", headers=h).json()[0]["completed_sessions"] == 1


def test_learning_references_are_owner_checked(client: TestClient) -> None:
    a, b = two_users(client)
    skill = client.post("/api/v1/learning/skills", headers=a, json={"name": "Python"}).json()
    assert (
        client.post("/api/v1/learning/goals", headers=b, json={"title": "x", "skill_id": skill["id"]}).status_code
        == 400
    )
    assert (
        client.post("/api/v1/learning/practice", headers=b, json={"title": "x", "skill_id": skill["id"]}).status_code
        == 400
    )
    assert client.get("/api/v1/learning/skills", headers=b).json()["total"] == 0
    assert client.post("/api/v1/learning/skills", headers=a, json={"name": "x", "target_level": 11}).status_code == 422


def test_study_reminders_once(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    client.post(
        "/api/v1/learning/sessions",
        headers=h,
        json={"title": "Statistics", "scheduled_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()},
    )
    assert scan_study_reminders(db) == 1
    assert scan_study_reminders(db) == 0


def test_career_pipeline_interviews_and_question_practice(client: TestClient, db: Session) -> None:
    h = auth_header(register(client, timezone="Asia/Kolkata")["access_token"])
    r1 = client.post("/api/v1/career/resumes", headers=h, json={"title": "Data analyst CV", "is_primary": True}).json()
    r2 = client.post(
        "/api/v1/career/resumes", headers=h, json={"title": "Engineer CV", "version": "v2", "is_primary": True}
    ).json()
    resumes = {r["id"]: r for r in client.get("/api/v1/career/resumes", headers=h).json()["items"]}
    assert resumes[r2["id"]]["is_primary"] and not resumes[r1["id"]]["is_primary"]
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    app_ = client.post(
        "/api/v1/career/applications",
        headers=h,
        json={"company": "Acme", "role": "Data Engineer", "resume_id": r2["id"], "follow_up_on": today.isoformat()},
    ).json()
    assert app_["applied_on"] == today.isoformat() and app_["status"] == "applied"
    iv = client.post(
        "/api/v1/career/interviews",
        headers=h,
        json={
            "application_id": app_["id"],
            "scheduled_at": (datetime.now(UTC) + timedelta(hours=20)).isoformat(),
            "round": "Technical",
        },
    )
    assert iv.status_code == 201
    client.patch(f"/api/v1/career/applications/{app_['id']}", headers=h, json={"status": "interviewing"})
    ov = client.get("/api/v1/career/overview", headers=h).json()
    assert ov["by_status"] == {"interviewing": 1} and ov["upcoming_interviews"][0]["company"] == "Acme"
    assert scan_career_reminders(db) == 2  # follow-up today + interview within 24h
    assert scan_career_reminders(db) == 0
    q = client.post(
        "/api/v1/career/questions", headers=h, json={"question": "Explain a LEFT JOIN", "topic": "SQL"}
    ).json()
    p = client.post(
        f"/api/v1/career/questions/{q['id']}/practice", headers=h, json={"confidence": 4, "notes": "Good"}
    ).json()
    assert p["times_practiced"] == 1 and p["confidence"] == 4
    assert len(client.get(f"/api/v1/career/questions/{q['id']}/practice", headers=h).json()) == 1


def test_finance_transactions_categories_and_reports(client: TestClient) -> None:
    h = auth_header(register(client)["access_token"])
    client.patch("/api/v1/users/me/preferences", headers=h, json={"default_currency": "INR"})
    month = datetime.now(UTC).date().strftime("%Y-%m")
    post = lambda **kw: client.post("/api/v1/finance/transactions", headers=h, json=kw)  # noqa: E731
    assert post(kind="income", description="Salary", amount="50000", category="salary").status_code == 201
    assert post(description="Groceries", amount="2500.50", category="Food").json()["category"] == "food"
    post(description="Movie", amount="500", category="entertainment", payment_method="UPI")
    post(description="Book", amount="20", currency="USD", category="education")
    assert post(description="Bad", amount="0").status_code == 422
    assert post(description="Bad", amount="10", category="Not Valid!").status_code == 422

    s = client.get("/api/v1/finance/summary", headers=h).json()
    assert s["currency"] == "INR" and s["income"] == "50000.00" and s["expense"] == "3000.50" and s["net"] == "46999.50"
    assert s["other_currencies"] == ["USD"] and s["top_categories"][0] == {"category": "food", "total": "2500.50"}
    series = client.get("/api/v1/finance/reports/monthly", headers=h, params={"months": 3}).json()
    assert len(series) == 3 and series[-1]["month"] == month and series[-1]["expense"] == "3000.50"
    cats = client.get("/api/v1/finance/reports/categories", headers=h).json()
    assert [c["category"] for c in cats] == ["food", "entertainment"]
    assert client.get("/api/v1/finance/transactions", headers=h, params={"kind": "income"}).json()["total"] == 1
    # Custom categories
    assert client.post("/api/v1/finance/categories", headers=h, json={"name": "Pets"}).status_code == 201
    assert client.post("/api/v1/finance/categories", headers=h, json={"name": "pets"}).status_code == 409
    assert "pets" in client.get("/api/v1/finance/categories", headers=h).json()["expense"]
    # Phase 1 /expenses only shows expenses.
    assert all(e["description"] != "Salary" for e in client.get("/api/v1/expenses", headers=h).json()["items"])


def test_budget_alerts_fire_once_per_threshold(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    month = datetime.now(UTC).date().strftime("%Y-%m")
    b = client.post("/api/v1/finance/budgets", headers=h, json={"category": "food", "amount": "100"}).json()
    assert (
        client.post("/api/v1/finance/budgets", headers=h, json={"category": "food", "amount": "50"}).status_code == 409
    )
    client.post(
        "/api/v1/finance/transactions", headers=h, json={"description": "Lunch", "amount": "85", "category": "food"}
    )
    client.post(
        "/api/v1/finance/transactions", headers=h, json={"description": "Snack", "amount": "5", "category": "food"}
    )
    st = client.get("/api/v1/finance/budgets/status", headers=h).json()
    assert st[0]["utilization"] == 90.0 and st[0]["status"] == "warning" and st[0]["remaining"] == "10.00"
    client.post(
        "/api/v1/finance/transactions", headers=h, json={"description": "Dinner", "amount": "20", "category": "food"}
    )
    titles = db.scalars(select(Notification.title).order_by(Notification.created_at)).all()
    assert len(titles) == 2 and titles[0].startswith("Budget warning") and titles[1].startswith("Over budget")
    # A month-specific budget overrides the recurring one.
    client.post("/api/v1/finance/budgets", headers=h, json={"category": "food", "amount": "500", "month": month})
    st = client.get("/api/v1/finance/budgets/status", headers=h, params={"month": month}).json()
    assert st[0]["amount"] == "500.00" and st[0]["status"] == "ok"
    assert client.delete(f"/api/v1/finance/budgets/{b['id']}", headers=h).status_code == 204


def test_subscriptions_reminders_advance_and_mark_paid(client: TestClient, db: Session) -> None:
    h = auth_header(register(client)["access_token"])
    today = datetime.now(UTC).date()
    sub = client.post(
        "/api/v1/finance/subscriptions",
        headers=h,
        json={
            "name": "Music",
            "amount": "9.99",
            "currency": "USD",
            "next_payment_date": (today + timedelta(days=2)).isoformat(),
        },
    ).json()
    old = client.post(
        "/api/v1/finance/subscriptions",
        headers=h,
        json={
            "name": "Cloud",
            "amount": "2",
            "currency": "USD",
            "billing_cycle": "weekly",
            "next_payment_date": (today - timedelta(days=15)).isoformat(),
            "remind_days_before": 0,
        },
    ).json()
    assert scan_subscriptions(db) == 1
    assert scan_subscriptions(db) == 0
    cloud = db.get(Subscription, __import__("uuid").UUID(old["id"]))
    assert cloud is not None and cloud.next_payment_date >= today and (cloud.next_payment_date - today).days < 7
    paid = client.post(f"/api/v1/finance/subscriptions/{sub['id']}/mark-paid", headers=h).json()
    assert paid["next_payment_date"] > sub["next_payment_date"]
    txs = client.get("/api/v1/finance/transactions", headers=h).json()["items"]
    assert len(txs) == 1 and txs[0]["subscription_id"] == sub["id"] and txs[0]["spent_on"] == sub["next_payment_date"]
    summary = client.get("/api/v1/finance/summary", headers=h, params={"currency": "USD"}).json()
    assert float(summary["subscriptions_monthly"]) > 9.99
