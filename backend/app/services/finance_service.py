"""Budgets, subscriptions and reports, computed only from the user's own transactions."""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Budget, Subscription, Transaction, User
from app.services.notifications import notify
from app.utils.recurrence import add_months
from app.utils.time import local_today

CYCLE_MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}
MONTHLY_FACTOR = {
    "weekly": Decimal("52") / Decimal("12"),
    "monthly": Decimal(1),
    "quarterly": Decimal(1) / 3,
    "yearly": Decimal(1) / 12,
}


def month_bounds(month: str) -> tuple[date, date]:
    y, m = (int(x) for x in month.split("-"))
    start = date(y, m, 1)
    return start, add_months(start, 1, 1)


def month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def advance(d: date, cycle: str) -> date:
    return d + timedelta(weeks=1) if cycle == "weekly" else add_months(d, CYCLE_MONTHS[cycle])


def spent_by_category(db: Session, user_id: uuid.UUID, month: str, currency: str) -> dict[str, Decimal]:
    start, end = month_bounds(month)
    rows = db.execute(
        select(Transaction.category, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == user_id,
            Transaction.kind == "expense",
            Transaction.currency == currency,
            Transaction.spent_on >= start,
            Transaction.spent_on < end,
        )
        .group_by(Transaction.category)
    ).all()
    return {c: Decimal(s) for c, s in rows}


def effective_budgets(db: Session, user_id: uuid.UUID, month: str) -> list[Budget]:
    """Month-specific budgets override recurring (month = NULL) ones for the same category."""
    rows = db.scalars(
        select(Budget).where(Budget.user_id == user_id, (Budget.month == month) | Budget.month.is_(None))
    ).all()
    chosen: dict[str | None, Budget] = {}
    for b in sorted(rows, key=lambda b: b.month is not None):  # recurring first, month-specific wins
        chosen[b.category] = b
    return list(chosen.values())


def budget_status(db: Session, user: User, month: str) -> list[dict[str, Any]]:
    out = []
    cache: dict[str, dict[str, Decimal]] = {}
    for b in effective_budgets(db, user.id, month):
        spent_map = cache.setdefault(b.currency, spent_by_category(db, user.id, month, b.currency))
        spent = sum(spent_map.values(), Decimal(0)) if b.category is None else spent_map.get(b.category, Decimal(0))
        pct = float(spent / b.amount * 100) if b.amount else 0.0
        out.append(
            {
                "budget_id": str(b.id),
                "category": b.category,
                "month": month,
                "recurring": b.month is None,
                "currency": b.currency,
                "amount": str(b.amount),
                "spent": str(spent.quantize(Decimal("0.01"))),
                "remaining": str((b.amount - spent).quantize(Decimal("0.01"))),
                "utilization": round(pct, 1),
                "status": "over" if pct > 100 else "warning" if pct >= 80 else "ok",
            }
        )
    out.sort(key=lambda r: (r["category"] is not None, r["category"] or ""))
    return out


def check_budget_alerts(db: Session, user: User, spent_on: date) -> int:
    """After an expense changes: notify once per budget/month/threshold (80% and 100%)."""
    month = month_key(spent_on)
    n = 0
    for row in budget_status(db, user, month):
        for threshold in (100, 80):
            if row["utilization"] >= threshold:
                label = row["category"] or "overall"
                title = (
                    f"Over budget: {label} ({row['utilization']:.0f}%)"
                    if threshold == 100
                    else f"Budget warning: {label} at {row['utilization']:.0f}%"
                )
                if notify(
                    db,
                    user.id,
                    "budget",
                    title,
                    f"Spent {row['spent']} of {row['amount']} {row['currency']} in {month}.",
                    "/finance?tab=budgets",
                    f"budget:{row['budget_id']}:{month}:{threshold}",
                ):
                    n += 1
                break
    db.commit()
    return n


def scan_subscriptions(db: Session) -> int:
    """Advances past payment dates and sends one renewal reminder per payment date."""
    n = 0
    rows = db.execute(
        select(Subscription, User)
        .join(User, User.id == Subscription.user_id)
        .where(Subscription.is_active.is_(True))
        .limit(5000)
    ).all()
    for sub, user in rows:
        today = local_today(user.preferences.timezone)
        guard = 0
        while sub.next_payment_date < today and guard < 600:  # idempotent catch-up
            sub.next_payment_date = advance(sub.next_payment_date, sub.billing_cycle)
            guard += 1
        days_left = (sub.next_payment_date - today).days
        if 0 <= days_left <= sub.remind_days_before:
            when = "today" if days_left == 0 else "tomorrow" if days_left == 1 else f"in {days_left} days"
            if notify(
                db,
                user.id,
                "subscription",
                f"{sub.name} renews {when}",
                f"{sub.amount} {sub.currency} · {sub.billing_cycle}",
                "/finance?tab=subscriptions",
                f"subscription:{sub.id}:{sub.next_payment_date.isoformat()}",
            ):
                n += 1
    db.commit()
    return n


def mark_paid(db: Session, user: User, sub: Subscription) -> Transaction | None:
    """Logs the current payment as an expense (once per payment date) and moves to the next date."""
    stmt = (
        insert(Transaction)
        .values(
            id=uuid.uuid4(),
            user_id=user.id,
            kind="expense",
            description=sub.name,
            amount=sub.amount,
            currency=sub.currency,
            category=sub.category,
            payment_method=sub.payment_method,
            spent_on=sub.next_payment_date,
            subscription_id=sub.id,
        )
        .on_conflict_do_nothing(
            index_elements=["subscription_id", "spent_on"], index_where=Transaction.subscription_id.is_not(None)
        )
        .returning(Transaction.id)
    )
    tx_id = db.scalar(stmt)
    paid_on = sub.next_payment_date
    sub.next_payment_date = advance(sub.next_payment_date, sub.billing_cycle)
    db.commit()
    if tx_id:
        check_budget_alerts(db, user, paid_on)
    return db.get(Transaction, tx_id) if tx_id else None


def summary(db: Session, user: User, month: str, currency: str) -> dict[str, Any]:
    start, end = month_bounds(month)
    prev_start, prev_end = month_bounds(month_key(add_months(start, -1, 1)))

    def totals(a: date, b: date) -> dict[str, Decimal]:
        rows = db.execute(
            select(Transaction.kind, func.sum(Transaction.amount), func.count())
            .where(
                Transaction.user_id == user.id,
                Transaction.currency == currency,
                Transaction.spent_on >= a,
                Transaction.spent_on < b,
            )
            .group_by(Transaction.kind)
        ).all()
        out = {"income": Decimal(0), "expense": Decimal(0), "count": Decimal(0)}
        for kind, s, c in rows:
            out[kind] = Decimal(s)
            out["count"] += c
        return out

    cur, prev = totals(start, end), totals(prev_start, prev_end)
    cats = spent_by_category(db, user.id, month, currency)
    currencies = db.scalars(
        select(Transaction.currency)
        .where(Transaction.user_id == user.id, Transaction.spent_on >= start, Transaction.spent_on < end)
        .distinct()
    ).all()

    def change(a: Decimal, b: Decimal) -> float | None:
        return None if b == 0 else round(float((a - b) / b * 100), 1)

    subs = db.scalars(
        select(Subscription).where(
            Subscription.user_id == user.id, Subscription.is_active.is_(True), Subscription.currency == currency
        )
    ).all()
    monthly_subs = sum((s.amount * MONTHLY_FACTOR[s.billing_cycle] for s in subs), Decimal(0))
    return {
        "month": month,
        "currency": currency,
        "income": str(cur["income"]),
        "expense": str(cur["expense"]),
        "net": str(cur["income"] - cur["expense"]),
        "transactions": int(cur["count"]),
        "expense_change_pct": change(cur["expense"], prev["expense"]),
        "income_change_pct": change(cur["income"], prev["income"]),
        "previous_expense": str(prev["expense"]),
        "top_categories": [{"category": c, "total": str(t)} for c, t in sorted(cats.items(), key=lambda x: -x[1])[:8]],
        "other_currencies": sorted(c for c in currencies if c != currency),
        "subscriptions_monthly": str(monthly_subs.quantize(Decimal("0.01"))),
    }


def monthly_series(db: Session, user: User, months: int, currency: str) -> list[dict[str, Any]]:
    today = local_today(user.preferences.timezone)
    first = add_months(date(today.year, today.month, 1), -(months - 1), 1)
    rows = db.execute(
        select(
            func.date_trunc("month", Transaction.spent_on).label("m"), Transaction.kind, func.sum(Transaction.amount)
        )
        .where(Transaction.user_id == user.id, Transaction.currency == currency, Transaction.spent_on >= first)
        .group_by("m", Transaction.kind)
    ).all()
    data: dict[str, dict[str, Decimal]] = {}
    for m, kind, s in rows:
        data.setdefault(month_key(m.date() if hasattr(m, "date") else m), {})[kind] = Decimal(s)
    out = []
    for i in range(months):
        key = month_key(add_months(first, i, 1))
        inc, exp = data.get(key, {}).get("income", Decimal(0)), data.get(key, {}).get("expense", Decimal(0))
        out.append({"month": key, "income": str(inc), "expense": str(exp), "net": str(inc - exp)})
    return out
