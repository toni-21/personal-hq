"""Finance entries, budgets and savings goals."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    Uuid,
    func,
    select,
)

from app import auth, database
from app.owner import OWNER_ID, metadata

stamp = DateTime(timezone=True)
EntryKind = Literal["income", "expense", "saving"]

finance_entries = Table(
    "finance_entries",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("kind", String(16), nullable=False),
    Column("amount", Numeric(12, 2), nullable=False),
    Column("category", String(60), nullable=False, default=""),
    Column("note", Text, nullable=False, default=""),
    Column("occurred_on", Date, nullable=False, default=date.today),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)
Index(
    "finance_entries_user_date_idx",
    finance_entries.c.user_id,
    finance_entries.c.occurred_on.desc(),
)

finance_budgets = Table(
    "finance_budgets",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("category", String(60), nullable=False),
    Column("monthly_limit", Numeric(12, 2), nullable=False),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)
Index(
    "finance_budgets_user_category_idx",
    finance_budgets.c.user_id,
    func.lower(finance_budgets.c.category),
    unique=True,
)

finance_goals = Table(
    "finance_goals",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("name", String(80), nullable=False),
    Column("target_amount", Numeric(12, 2), nullable=False),
    Column("saved_amount", Numeric(12, 2), nullable=False, default=0),
    Column("target_date", Date),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)
Index("finance_goals_user_idx", finance_goals.c.user_id)


def _require(request: Request) -> None:
    with database.engine().begin() as conn:
        auth.require(request, conn)


def _number(value: Any) -> float:
    return float(value or 0)


def _entry(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "kind": row["kind"],
        "amount": _number(row["amount"]),
        "category": row["category"],
        "note": row["note"],
        "occurred_on": row["occurred_on"].isoformat(),
        "created_at": auth.utc(row["created_at"]).isoformat(),
    }


def _budget(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "category": row["category"],
        "monthly_limit": _number(row["monthly_limit"]),
        "updated_at": auth.utc(row["updated_at"]).isoformat(),
    }


def _goal(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "target_amount": _number(row["target_amount"]),
        "saved_amount": _number(row["saved_amount"]),
        "target_date": row["target_date"].isoformat() if row["target_date"] else None,
        "updated_at": auth.utc(row["updated_at"]).isoformat(),
    }


class EntryCreate(BaseModel):
    kind: EntryKind
    amount: Decimal = Field(gt=0, le=Decimal(1000000))
    category: str = Field(default="", max_length=60)
    note: str = Field(default="", max_length=2000)
    occurred_on: date


class EntryEdit(BaseModel):
    kind: EntryKind | None = None
    amount: Decimal | None = Field(default=None, gt=0, le=Decimal(1000000))
    category: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=2000)
    occurred_on: date | None = None

    @model_validator(mode="after")
    def require_a_field(self) -> "EntryEdit":
        if not self.model_fields_set:
            raise ValueError("At least one field is required.")
        return self


class BudgetCreate(BaseModel):
    category: str = Field(min_length=1, max_length=60)
    monthly_limit: Decimal = Field(gt=0, le=Decimal(1000000))


class BudgetEdit(BaseModel):
    category: str | None = Field(default=None, min_length=1, max_length=60)
    monthly_limit: Decimal | None = Field(default=None, gt=0, le=Decimal(1000000))

    @model_validator(mode="after")
    def require_a_field(self) -> "BudgetEdit":
        if not self.model_fields_set:
            raise ValueError("At least one field is required.")
        return self


class GoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    target_amount: Decimal = Field(gt=0, le=Decimal(1000000))
    saved_amount: Decimal = Field(default=Decimal(0), ge=0)
    target_date: date | None = None


class GoalEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    target_amount: Decimal | None = Field(default=None, gt=0, le=Decimal(1000000))
    saved_amount: Decimal | None = Field(default=None, ge=0)
    target_date: date | None = None

    @model_validator(mode="after")
    def require_a_field(self) -> "GoalEdit":
        if not self.model_fields_set:
            raise ValueError("At least one field is required.")
        return self


router = APIRouter(prefix="/api/finance")


@router.get("")
def read_finance(request: Request) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        entries = (
            conn.execute(
                select(finance_entries)
                .where(finance_entries.c.user_id == OWNER_ID)
                .order_by(
                    finance_entries.c.occurred_on.desc(),
                    finance_entries.c.created_at.desc(),
                )
                .limit(500)
            )
            .mappings()
            .all()
        )
        budgets = (
            conn.execute(
                select(finance_budgets)
                .where(finance_budgets.c.user_id == OWNER_ID)
                .order_by(func.lower(finance_budgets.c.category))
            )
            .mappings()
            .all()
        )
        goals = (
            conn.execute(
                select(finance_goals)
                .where(finance_goals.c.user_id == OWNER_ID)
                .order_by(func.lower(finance_goals.c.name))
            )
            .mappings()
            .all()
        )
    return {
        "entries": [_entry(row) for row in entries],
        "budgets": [_budget(row) for row in budgets],
        "goals": [_goal(row) for row in goals],
    }


@router.post("/entries", status_code=201)
def create_entry(request: Request, data: EntryCreate) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                finance_entries.insert()
                .values(
                    user_id=OWNER_ID,
                    kind=data.kind,
                    amount=data.amount,
                    category=data.category.strip(),
                    note=data.note,
                    occurred_on=data.occurred_on,
                )
                .returning(finance_entries)
            )
            .mappings()
            .one()
        )
    return _entry(row)


@router.patch("/entries/{entry_id}")
def update_entry(entry_id: UUID, request: Request, data: EntryEdit) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                finance_entries.update()
                .where(
                    finance_entries.c.id == entry_id,
                    finance_entries.c.user_id == OWNER_ID,
                )
                .values(**data.model_dump(exclude_unset=True))
                .returning(finance_entries)
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise HTTPException(404, "Finance entry not found.")
    return _entry(row)


@router.delete("/entries/{entry_id}")
def delete_entry(entry_id: UUID, request: Request) -> dict[str, bool]:
    _require(request)
    with database.engine().begin() as conn:
        deleted = conn.execute(
            finance_entries.delete().where(
                finance_entries.c.id == entry_id,
                finance_entries.c.user_id == OWNER_ID,
            )
        ).rowcount
    if not deleted:
        raise HTTPException(404, "Finance entry not found.")
    return {"deleted": True}


@router.post("/budgets", status_code=201)
def create_budget(request: Request, data: BudgetCreate) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        existing = conn.execute(
            select(finance_budgets.c.id).where(
                finance_budgets.c.user_id == OWNER_ID,
                func.lower(finance_budgets.c.category) == data.category.strip().lower(),
            )
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(409, "A budget for that category already exists.")
        row = (
            conn.execute(
                finance_budgets.insert()
                .values(
                    user_id=OWNER_ID,
                    category=data.category.strip(),
                    monthly_limit=data.monthly_limit,
                )
                .returning(finance_budgets)
            )
            .mappings()
            .one()
        )
    return _budget(row)


@router.patch("/budgets/{budget_id}")
def update_budget(
    budget_id: UUID, request: Request, data: BudgetEdit
) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                finance_budgets.update()
                .where(
                    finance_budgets.c.id == budget_id,
                    finance_budgets.c.user_id == OWNER_ID,
                )
                .values(
                    **{
                        key: value.strip()
                        if key == "category" and isinstance(value, str)
                        else value
                        for key, value in data.model_dump(exclude_unset=True).items()
                    },
                    updated_at=datetime.now(UTC),
                )
                .returning(finance_budgets)
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise HTTPException(404, "Budget not found.")
    return _budget(row)


@router.delete("/budgets/{budget_id}")
def delete_budget(budget_id: UUID, request: Request) -> dict[str, bool]:
    _require(request)
    with database.engine().begin() as conn:
        deleted = conn.execute(
            finance_budgets.delete().where(
                finance_budgets.c.id == budget_id,
                finance_budgets.c.user_id == OWNER_ID,
            )
        ).rowcount
    if not deleted:
        raise HTTPException(404, "Budget not found.")
    return {"deleted": True}


@router.post("/goals", status_code=201)
def create_goal(request: Request, data: GoalCreate) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                finance_goals.insert()
                .values(
                    user_id=OWNER_ID,
                    name=data.name.strip(),
                    target_amount=data.target_amount,
                    saved_amount=data.saved_amount,
                    target_date=data.target_date,
                )
                .returning(finance_goals)
            )
            .mappings()
            .one()
        )
    return _goal(row)


@router.patch("/goals/{goal_id}")
def update_goal(goal_id: UUID, request: Request, data: GoalEdit) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                finance_goals.update()
                .where(
                    finance_goals.c.id == goal_id,
                    finance_goals.c.user_id == OWNER_ID,
                )
                .values(
                    **data.model_dump(exclude_unset=True), updated_at=datetime.now(UTC)
                )
                .returning(finance_goals)
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise HTTPException(404, "Savings goal not found.")
    return _goal(row)


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: UUID, request: Request) -> dict[str, bool]:
    _require(request)
    with database.engine().begin() as conn:
        deleted = conn.execute(
            finance_goals.delete().where(
                finance_goals.c.id == goal_id,
                finance_goals.c.user_id == OWNER_ID,
            )
        ).rowcount
    if not deleted:
        raise HTTPException(404, "Savings goal not found.")
    return {"deleted": True}
