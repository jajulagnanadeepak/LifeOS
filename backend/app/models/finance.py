"""Budgets, subscriptions and custom categories (transactions live in productivity.py)."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, Index, Integer, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.productivity import owner_column


class FinanceCategory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "finance_categories"
    __table_args__ = (
        Index("uq_finance_categories_user_kind_name", "user_id", "kind", "name", unique=True),
        CheckConstraint("kind IN ('expense','income')", name="kind"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    kind: Mapped[str] = mapped_column(String(7), default="expense", nullable=False)
    color: Mapped[str | None] = mapped_column(String(20))


class Budget(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """`month` = 'YYYY-MM' for one month or NULL for every month; `category` NULL = overall."""

    __tablename__ = "budgets"
    __table_args__ = (
        Index(
            "uq_budgets_user_month_category",
            "user_id",
            text("coalesce(month, '')"),
            text("coalesce(category, '')"),
            unique=True,
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    month: Mapped[str | None] = mapped_column(String(7))
    category: Mapped[str | None] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)


class Subscription(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        Index("ix_subscriptions_user_next", "user_id", "next_payment_date"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("billing_cycle IN ('weekly','monthly','quarterly','yearly')", name="cycle"),
    )

    user_id: Mapped[uuid.UUID] = owner_column()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(10), default="monthly", nullable=False)
    next_payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="bills", nullable=False)
    payment_method: Mapped[str | None] = mapped_column(String(40))
    remind_days_before: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    url: Mapped[str | None] = mapped_column(String(2000))
    notes: Mapped[str | None] = mapped_column(Text)
