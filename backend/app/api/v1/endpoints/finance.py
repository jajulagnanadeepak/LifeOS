import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app.api.crud import CrudSpec, build_crud_router
from app.api.deps import CurrentUser, DbSession
from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import Budget, FinanceCategory, Subscription, Transaction, User
from app.repositories.owned import OwnedRepository
from app.schemas.common import HttpUrl, OptionalStr, ORMModel, Page, RequiredStr
from app.schemas.records import (
    CATEGORY_PATTERN,
    DEFAULT_EXPENSE_CATEGORIES,
    DEFAULT_INCOME_CATEGORIES,
    TransactionCreate,
    TransactionRead,
    TransactionUpdate,
)
from app.services import finance_service
from app.utils.pagination import PageParams, page_params
from app.utils.text import escape_like
from app.utils.time import local_today

router = APIRouter(prefix="/finance", tags=["finance"])
MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"


# ---------------------------------------------------------------- transactions
def _tx(db: Session, user: User, tx_id: uuid.UUID) -> Transaction:
    t = OwnedRepository(db, Transaction, user.id).get(tx_id)
    if t is None:
        raise NotFoundError("Transaction not found")
    return t


@router.get("/transactions", response_model=Page[TransactionRead])
def list_transactions(
    db: DbSession,
    user: CurrentUser,
    page: Annotated[PageParams, Depends(page_params)],
    kind: Literal["expense", "income"] | None = None,
    category: str | None = Query(default=None, max_length=40),
    month: str | None = Query(default=None, pattern=MONTH),
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(default=None, max_length=200),
    sort: Literal["date", "amount"] = "date",
) -> Page[TransactionRead]:
    filters: list[ColumnElement[bool]] = []
    if kind:
        filters.append(Transaction.kind == kind)
    if category:
        filters.append(Transaction.category == category)
    if month:
        start, end = finance_service.month_bounds(month)
        filters += [Transaction.spent_on >= start, Transaction.spent_on < end]
    if date_from:
        filters.append(Transaction.spent_on >= date_from)
    if date_to:
        filters.append(Transaction.spent_on <= date_to)
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(Transaction.description.ilike(pattern, escape="\\"), Transaction.notes.ilike(pattern, escape="\\"))
        )
    order = (
        [Transaction.spent_on.desc(), Transaction.created_at.desc()] if sort == "date" else [Transaction.amount.desc()]
    )
    items, total = OwnedRepository(db, Transaction, user.id).list(
        filters=filters, order_by=order, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[TransactionRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset
    )


@router.post("/transactions", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
def create_transaction(data: TransactionCreate, db: DbSession, user: CurrentUser) -> TransactionRead:
    values = data.model_dump()
    values["currency"] = values.get("currency") or user.preferences.default_currency
    values["spent_on"] = values.get("spent_on") or local_today(user.preferences.timezone)
    tx = OwnedRepository(db, Transaction, user.id).create(**values)
    if tx.kind == "expense":
        finance_service.check_budget_alerts(db, user, tx.spent_on)
    return TransactionRead.model_validate(tx)


@router.patch("/transactions/{tx_id}", response_model=TransactionRead)
def update_transaction(tx_id: uuid.UUID, data: TransactionUpdate, db: DbSession, user: CurrentUser) -> TransactionRead:
    values = data.model_dump(exclude_unset=True)
    for required in ("kind", "description", "amount", "currency", "category", "spent_on"):
        if required in values and values[required] is None:
            values.pop(required)
    tx = OwnedRepository(db, Transaction, user.id).update(_tx(db, user, tx_id), values)
    if tx.kind == "expense":
        finance_service.check_budget_alerts(db, user, tx.spent_on)
    return TransactionRead.model_validate(tx)


@router.delete("/transactions/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(tx_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    OwnedRepository(db, Transaction, user.id).delete(_tx(db, user, tx_id))


# ---------------------------------------------------------------- categories
class CategoryCreate(BaseModel):
    name: str = Field(pattern=CATEGORY_PATTERN)
    kind: Literal["expense", "income"] = "expense"
    color: str | None = Field(default=None, max_length=20)

    _n = field_validator("name", mode="before")(lambda v: v.strip().lower() if isinstance(v, str) else v)


class CategoryRead(ORMModel):
    id: uuid.UUID
    name: str
    kind: str
    color: str | None


@router.get("/categories")
def categories(db: DbSession, user: CurrentUser) -> dict[str, Any]:
    custom = db.scalars(
        select(FinanceCategory).where(FinanceCategory.user_id == user.id).order_by(FinanceCategory.name)
    ).all()
    used = db.execute(
        select(Transaction.kind, Transaction.category).where(Transaction.user_id == user.id).distinct()
    ).all()
    expense = list(
        dict.fromkeys(
            DEFAULT_EXPENSE_CATEGORIES
            + [c.name for c in custom if c.kind == "expense"]
            + [c for k, c in used if k == "expense"]
        )
    )
    income = list(
        dict.fromkeys(
            DEFAULT_INCOME_CATEGORIES
            + [c.name for c in custom if c.kind == "income"]
            + [c for k, c in used if k == "income"]
        )
    )
    return {
        "expense": expense,
        "income": income,
        "custom": [CategoryRead.model_validate(c).model_dump(mode="json") for c in custom],
    }


@router.post("/categories", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
def create_category(data: CategoryCreate, db: DbSession, user: CurrentUser) -> CategoryRead:
    defaults = DEFAULT_EXPENSE_CATEGORIES if data.kind == "expense" else DEFAULT_INCOME_CATEGORIES
    exists = db.scalar(
        select(FinanceCategory.id).where(
            FinanceCategory.user_id == user.id, FinanceCategory.kind == data.kind, FinanceCategory.name == data.name
        )
    )
    if exists or data.name in defaults:
        raise ConflictError("That category already exists")
    return CategoryRead.model_validate(OwnedRepository(db, FinanceCategory, user.id).create(**data.model_dump()))


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    """Removes the custom category from pickers; existing transactions keep their label."""
    repo = OwnedRepository(db, FinanceCategory, user.id)
    c = repo.get(category_id)
    if c is None:
        raise NotFoundError("Category not found")
    repo.delete(c)


# ---------------------------------------------------------------- budgets
class BudgetCreate(BaseModel):
    month: str | None = Field(default=None, pattern=MONTH)
    category: str | None = Field(default=None, pattern=CATEGORY_PATTERN)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class BudgetUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class BudgetRead(ORMModel):
    id: uuid.UUID
    month: str | None
    category: str | None
    amount: Decimal
    currency: str
    created_at: datetime


@router.get("/budgets", response_model=list[BudgetRead])
def list_budgets(db: DbSession, user: CurrentUser) -> list[BudgetRead]:
    rows = db.scalars(
        select(Budget)
        .where(Budget.user_id == user.id)
        .order_by(Budget.month.nulls_first(), Budget.category.nulls_first())
    ).all()
    return [BudgetRead.model_validate(b) for b in rows]


@router.get("/budgets/status")
def budgets_status(
    db: DbSession, user: CurrentUser, month: str | None = Query(default=None, pattern=MONTH)
) -> list[dict[str, Any]]:
    return finance_service.budget_status(
        db, user, month or finance_service.month_key(local_today(user.preferences.timezone))
    )


@router.post("/budgets", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def create_budget(data: BudgetCreate, db: DbSession, user: CurrentUser) -> BudgetRead:
    exists = db.scalar(
        select(Budget.id).where(
            Budget.user_id == user.id,
            Budget.month.is_(None) if data.month is None else Budget.month == data.month,
            Budget.category.is_(None) if data.category is None else Budget.category == data.category,
        )
    )
    if exists:
        raise ConflictError("A budget for this category and month already exists; edit it instead")
    values = data.model_dump()
    values["currency"] = values["currency"] or user.preferences.default_currency
    b = OwnedRepository(db, Budget, user.id).create(**values)
    finance_service.check_budget_alerts(
        db,
        user,
        local_today(user.preferences.timezone) if data.month is None else finance_service.month_bounds(data.month)[0],
    )
    return BudgetRead.model_validate(b)


def _budget(db: Session, user: User, budget_id: uuid.UUID) -> Budget:
    b = OwnedRepository(db, Budget, user.id).get(budget_id)
    if b is None:
        raise NotFoundError("Budget not found")
    return b


@router.patch("/budgets/{budget_id}", response_model=BudgetRead)
def update_budget(budget_id: uuid.UUID, data: BudgetUpdate, db: DbSession, user: CurrentUser) -> BudgetRead:
    values = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    return BudgetRead.model_validate(OwnedRepository(db, Budget, user.id).update(_budget(db, user, budget_id), values))


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(budget_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    OwnedRepository(db, Budget, user.id).delete(_budget(db, user, budget_id))


# ---------------------------------------------------------------- subscriptions
Cycle = Literal["weekly", "monthly", "quarterly", "yearly"]


class SubscriptionCreate(BaseModel):
    name: RequiredStr = Field(max_length=200)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    billing_cycle: Cycle = "monthly"
    next_payment_date: date
    category: str = Field(default="bills", pattern=CATEGORY_PATTERN)
    payment_method: OptionalStr = Field(default=None, max_length=40)
    remind_days_before: int = Field(default=3, ge=0, le=30)
    is_active: bool = True
    url: HttpUrl = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=5_000)


class SubscriptionUpdate(BaseModel):
    name: RequiredStr | None = Field(default=None, max_length=200)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    billing_cycle: Cycle | None = None
    next_payment_date: date | None = None
    category: str | None = Field(default=None, pattern=CATEGORY_PATTERN)
    payment_method: OptionalStr = Field(default=None, max_length=40)
    remind_days_before: int | None = Field(default=None, ge=0, le=30)
    is_active: bool | None = None
    url: HttpUrl = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=5_000)


class SubscriptionRead(ORMModel):
    id: uuid.UUID
    name: str
    amount: Decimal
    currency: str
    billing_cycle: Cycle
    next_payment_date: date
    category: str
    payment_method: str | None
    remind_days_before: int
    is_active: bool
    url: str | None
    notes: str | None
    created_at: datetime


def _sub_defaults(_: Session, user: User, values: dict[str, Any], obj: Any) -> dict[str, Any]:
    if obj is None:
        values["currency"] = values.get("currency") or user.preferences.default_currency
    for required in (
        "amount",
        "currency",
        "billing_cycle",
        "next_payment_date",
        "category",
        "remind_days_before",
        "is_active",
        "name",
    ):
        if required in values and values[required] is None:
            values.pop(required)
    return values


sub_spec = CrudSpec(
    model=Subscription,
    read=SubscriptionRead,
    create=SubscriptionCreate,
    update=SubscriptionUpdate,
    prefix="/subscriptions",
    label="Subscription",
    tag="finance",
    search_fields=("name", "notes"),
    default_order=lambda: [Subscription.is_active.desc(), Subscription.next_payment_date],
    before_save=_sub_defaults,
)


@router.post("/subscriptions/{sub_id}/mark-paid", response_model=SubscriptionRead)
def mark_paid(sub_id: uuid.UUID, db: DbSession, user: CurrentUser) -> SubscriptionRead:
    sub = OwnedRepository(db, Subscription, user.id).get(sub_id)
    if sub is None:
        raise NotFoundError("Subscription not found")
    if not sub.is_active:
        raise AppError("This subscription is paused")
    finance_service.mark_paid(db, user, sub)
    db.refresh(sub)
    return SubscriptionRead.model_validate(sub)


# ---------------------------------------------------------------- reports
@router.get("/summary")
def summary(
    db: DbSession,
    user: CurrentUser,
    month: str | None = Query(default=None, pattern=MONTH),
    currency: str | None = Query(default=None, pattern=r"^[A-Z]{3}$"),
) -> dict[str, Any]:
    m = month or finance_service.month_key(local_today(user.preferences.timezone))
    return finance_service.summary(db, user, m, currency or user.preferences.default_currency)


@router.get("/reports/monthly")
def monthly(
    db: DbSession,
    user: CurrentUser,
    months: int = Query(default=6, ge=1, le=24),
    currency: str | None = Query(default=None, pattern=r"^[A-Z]{3}$"),
) -> list[dict[str, Any]]:
    return finance_service.monthly_series(db, user, months, currency or user.preferences.default_currency)


@router.get("/reports/categories")
def by_category(
    db: DbSession,
    user: CurrentUser,
    month: str | None = Query(default=None, pattern=MONTH),
    kind: Literal["expense", "income"] = "expense",
    currency: str | None = Query(default=None, pattern=r"^[A-Z]{3}$"),
) -> list[dict[str, Any]]:
    m = month or finance_service.month_key(local_today(user.preferences.timezone))
    start, end = finance_service.month_bounds(m)
    rows = db.execute(
        select(Transaction.category, func.sum(Transaction.amount), func.count())
        .where(
            Transaction.user_id == user.id,
            Transaction.kind == kind,
            Transaction.currency == (currency or user.preferences.default_currency),
            Transaction.spent_on >= start,
            Transaction.spent_on < end,
        )
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount).desc())
    ).all()
    return [{"category": c, "total": str(s), "count": n} for c, s, n in rows]


router.include_router(build_crud_router(sub_spec))
