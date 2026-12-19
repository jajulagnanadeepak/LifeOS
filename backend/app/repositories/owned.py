"""Generic repository for records owned by a single user.

Every query is scoped by `user_id`; there is no method that reads another user's row.
"""

import uuid
from collections.abc import Sequence
from typing import Any, Protocol

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import InstrumentedAttribute, Session


class _Owned(Protocol):
    id: Any
    user_id: Any


class OwnedRepository[M: _Owned]:
    def __init__(self, db: Session, model: type[M], user_id: uuid.UUID) -> None:
        self.db = db
        self.model = model
        self.user_id = user_id

    def _owner_clause(self) -> ColumnElement[bool]:
        col: InstrumentedAttribute[uuid.UUID] = self.model.user_id
        return col == self.user_id

    def get(self, record_id: uuid.UUID) -> M | None:
        stmt = select(self.model).where(self._owner_clause(), self.model.id == record_id)
        return self.db.scalar(stmt)

    def list(
        self,
        *,
        filters: Sequence[ColumnElement[bool]] = (),
        order_by: Sequence[Any] = (),
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[M], int]:
        base = select(self.model).where(self._owner_clause(), *filters)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        rows = self.db.scalars(base.order_by(*order_by).limit(limit).offset(offset)).all()
        return list(rows), total

    def create(self, **values: Any) -> M:
        obj = self.model(user_id=self.user_id, **values)  # type: ignore[call-arg]
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def update(self, obj: M, values: dict[str, Any]) -> M:
        for key, value in values.items():
            setattr(obj, key, value)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def delete(self, obj: M) -> None:
        self.db.delete(obj)
        self.db.commit()
