import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import Expense, User
from app.repositories.owned import OwnedRepository
from app.schemas.common import Page
from app.schemas.records import ExpenseCreate, ExpenseRead, ExpenseUpdate
from app.utils.pagination import PageParams, page_params
from app.utils.time import local_today

# Phase 1 compatibility API: expense-only view of /finance/transactions.
router = APIRouter(prefix="/expenses", tags=["expenses (compat)"])


def _repo(db: DbSession, user: CurrentUser) -> OwnedRepository[Expense]:
    return OwnedRepository(db, Expense, user.id)


Repo = Annotated[OwnedRepository[Expense], Depends(_repo)]


def _get(repo: OwnedRepository[Expense], eid: uuid.UUID) -> Expense:
    e = repo.get(eid)
    if e is None or e.kind != "expense":
        raise NotFoundError("Expense not found")
    return e


@router.get("", response_model=Page[ExpenseRead])
def list_expenses(repo: Repo, page: Annotated[PageParams, Depends(page_params)]) -> Page[ExpenseRead]:
    items, total = repo.list(
        filters=[Expense.kind == "expense"],
        order_by=[Expense.spent_on.desc(), Expense.created_at.desc()],
        limit=page.limit,
        offset=page.offset,
    )
    return Page(items=[ExpenseRead.model_validate(i) for i in items], total=total, limit=page.limit, offset=page.offset)


def _defaults(user: User, values: dict[str, object]) -> dict[str, object]:
    if not values.get("currency"):
        values["currency"] = user.preferences.default_currency
    if not values.get("spent_on"):
        values["spent_on"] = local_today(user.preferences.timezone)
    return values


@router.post("", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
def create_expense(data: ExpenseCreate, repo: Repo, user: CurrentUser) -> ExpenseRead:
    return ExpenseRead.model_validate(repo.create(**_defaults(user, data.model_dump())))


@router.patch("/{expense_id}", response_model=ExpenseRead)
def update_expense(expense_id: uuid.UUID, data: ExpenseUpdate, repo: Repo) -> ExpenseRead:
    values = data.model_dump(exclude_unset=True, exclude_none=True)
    return ExpenseRead.model_validate(repo.update(_get(repo, expense_id), values))


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(expense_id: uuid.UUID, repo: Repo) -> None:
    repo.delete(_get(repo, expense_id))
