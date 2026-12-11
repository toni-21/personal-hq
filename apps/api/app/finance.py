"""Finance entries, budgets and savings goals."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from app import auth, database, finance_ledger
from app.finance_models import (
    finance_accounts,
    finance_balances,
    finance_budget_periods,
    finance_budgets,
    finance_connections,
    finance_entries,
    finance_goals,
    finance_transactions,
)
from app.owner import OWNER_ID
from app.reports import _openrouter

EntryKind = Literal["income", "expense", "saving"]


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


def _digits(value: str | None) -> str:
    return "".join(character for character in (value or "") if character.isdigit())


def _account(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "bank_name": row["bank_name"],
        "nickname": row["nickname"],
        "masked_id": row["masked_id"],
        "holder_name": row["holder_name"],
        "sort_code": row["sort_code"],
        "account_last4": row["account_last4"],
        "iban_last4": row["iban_last4"],
        "currency": row["currency"],
        "kind": row["kind"],
        "active": bool(row["active"]),
        "connection_id": str(row["connection_id"]) if row["connection_id"] else None,
        "updated_at": auth.utc(row["updated_at"]).isoformat(),
    }


def _connection(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "bank_name": row["bank_name"],
        "environment": row["environment"],
        "status": row["status"],
        "expires_at": auth.utc(row["expires_at"]).isoformat()
        if row["expires_at"]
        else None,
        "last_sync_at": auth.utc(row["last_sync_at"]).isoformat()
        if row["last_sync_at"]
        else None,
        "last_success_at": auth.utc(row["last_success_at"]).isoformat()
        if row["last_success_at"]
        else None,
        "last_error": row["last_error"],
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


class AccountCreate(BaseModel):
    bank_name: str = Field(default="", max_length=80)
    nickname: str = Field(min_length=1, max_length=80)
    masked_id: str = Field(default="", max_length=80)
    holder_name: str = Field(default="", max_length=120)
    sort_code: str = Field(default="", max_length=8)
    account_number: str = Field(default="", max_length=8)
    iban_last4: str = Field(default="", max_length=4)
    currency: str = Field(default="GBP", min_length=3, max_length=3)
    kind: Literal["current", "savings", "credit"] = "current"


class AccountEdit(BaseModel):
    bank_name: str | None = Field(default=None, max_length=80)
    nickname: str | None = Field(default=None, min_length=1, max_length=80)
    masked_id: str | None = Field(default=None, max_length=80)
    holder_name: str | None = Field(default=None, max_length=120)
    sort_code: str | None = Field(default=None, max_length=8)
    account_number: str | None = Field(default=None, max_length=8)
    iban_last4: str | None = Field(default=None, max_length=4)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    kind: Literal["current", "savings", "credit"] | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def require_a_field(self) -> "AccountEdit":
        if not self.model_fields_set:
            raise ValueError("At least one field is required.")
        return self


class ImportRow(BaseModel):
    provider_id: str = Field(min_length=1, max_length=200)
    kind: Literal["purchase", "refund", "income", "saving", "fee", "transfer"] = (
        "purchase"
    )
    status: Literal["pending", "booked"] = "booked"
    booked_on: date | None = None
    value_on: date
    amount_minor: int = Field(gt=0)
    currency: str = Field(default="GBP", min_length=3, max_length=3)
    gbp_minor: int | None = Field(default=None, gt=0)
    fx_rate: Decimal | None = Field(default=None, gt=0)
    merchant: str = Field(default="", max_length=200)
    reference: str = Field(default="", max_length=200)
    category: str = Field(default="", max_length=60)
    note: str = Field(default="", max_length=2000)


class ImportRequest(BaseModel):
    account_id: UUID
    source: Literal["enable_banking", "csv", "manual"] = "csv"
    rows: list[ImportRow] = Field(min_length=1, max_length=1000)


class AnalyzeRequest(BaseModel):
    headers: list[str] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def safe_headers(self) -> "AnalyzeRequest":
        if any(len(header) > 80 for header in self.headers):
            raise ValueError("A header is too long.")
        return self


class AnnotationEdit(BaseModel):
    category: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=2000)
    excluded: bool | None = None
    excluded_reason: str | None = Field(default=None, max_length=200)
    review_state: Literal["new", "categorised", "excluded", "review"] | None = None

    @model_validator(mode="after")
    def require_a_field(self) -> "AnnotationEdit":
        if not self.model_fields_set:
            raise ValueError("At least one field is required.")
        return self


class BudgetPeriodEdit(BaseModel):
    month: str = Field(min_length=7, max_length=7)
    allocation_minor: int = Field(ge=0)
    carry_minor: int = Field(default=0)
    closed: bool = False


router = APIRouter(prefix="/api/finance")


@router.get("")
def read_finance(
    request: Request,
    month: str | None = None,
) -> dict[str, Any]:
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
        accounts = (
            conn.execute(
                select(finance_accounts)
                .where(finance_accounts.c.user_id == OWNER_ID)
                .order_by(finance_accounts.c.created_at)
            )
            .mappings()
            .all()
        )
        overview = finance_ledger.overview(conn, month)
        transactions = finance_ledger.ledger(conn, month, limit=100)
    return {
        "entries": [_entry(row) for row in entries],
        "budgets": [_budget(row) for row in budgets],
        "goals": [_goal(row) for row in goals],
        "accounts": [_account(row) for row in accounts],
        "transactions": transactions["rows"],
        "overview": overview,
    }


@router.get("/overview")
def read_overview(
    request: Request,
    month: str | None = None,
) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        return finance_ledger.overview(conn, month)


@router.get("/transactions")
def read_transactions(
    request: Request,
    month: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    _require(request)
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    with database.engine().begin() as conn:
        return finance_ledger.ledger(conn, month, limit=limit, offset=offset)


@router.get("/accounts")
def read_accounts(request: Request) -> list[dict[str, Any]]:
    _require(request)
    with database.engine().begin() as conn:
        rows = (
            conn.execute(
                select(finance_accounts)
                .where(finance_accounts.c.user_id == OWNER_ID)
                .order_by(finance_accounts.c.created_at)
            )
            .mappings()
            .all()
        )
    return [_account(row) for row in rows]


@router.post("/accounts", status_code=201)
def create_account(request: Request, data: AccountCreate) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        last4 = _digits(data.account_number)[-4:]
        masked = data.masked_id.strip() or (f"•••• {last4}" if last4 else "")
        row = (
            conn.execute(
                finance_accounts.insert()
                .values(
                    user_id=OWNER_ID,
                    bank_name=data.bank_name.strip(),
                    nickname=data.nickname.strip(),
                    masked_id=masked,
                    holder_name=data.holder_name.strip(),
                    sort_code=_digits(data.sort_code),
                    account_last4=last4,
                    iban_last4=_digits(data.iban_last4)[-4:],
                    currency=data.currency.upper(),
                    kind=data.kind,
                )
                .returning(finance_accounts)
            )
            .mappings()
            .one()
        )
    return _account(row)


@router.patch("/accounts/{account_id}")
def update_account(
    account_id: UUID, request: Request, data: AccountEdit
) -> dict[str, Any]:
    _require(request)
    changes = data.model_dump(exclude_unset=True)
    account_number = changes.pop("account_number", None)
    if isinstance(changes.get("currency"), str):
        changes["currency"] = changes["currency"].upper()
    if isinstance(changes.get("sort_code"), str):
        changes["sort_code"] = _digits(changes["sort_code"])
    if isinstance(changes.get("iban_last4"), str):
        changes["iban_last4"] = _digits(changes["iban_last4"])[-4:]
    if account_number is not None:
        last4 = _digits(account_number)[-4:]
        changes["account_last4"] = last4
        if last4:
            changes["masked_id"] = f"•••• {last4}"
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                finance_accounts.update()
                .where(
                    finance_accounts.c.id == account_id,
                    finance_accounts.c.user_id == OWNER_ID,
                )
                .values(**changes, updated_at=datetime.now(UTC))
                .returning(finance_accounts)
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise HTTPException(404, "Finance account not found.")
    return _account(row)


@router.delete("/accounts/{account_id}")
def delete_account(account_id: UUID, request: Request) -> dict[str, bool]:
    _require(request)
    with database.engine().begin() as conn:
        conn.execute(
            finance_transactions.delete().where(
                finance_transactions.c.user_id == OWNER_ID,
                finance_transactions.c.account_id == account_id,
            )
        )
        conn.execute(
            finance_balances.delete().where(
                finance_balances.c.user_id == OWNER_ID,
                finance_balances.c.account_id == account_id,
            )
        )
        deleted = conn.execute(
            finance_accounts.delete().where(
                finance_accounts.c.id == account_id,
                finance_accounts.c.user_id == OWNER_ID,
            )
        ).rowcount
    if not deleted:
        raise HTTPException(404, "Finance account not found.")
    return {"deleted": True}


@router.post("/transactions/import")
def import_transactions(request: Request, data: ImportRequest) -> dict[str, int]:
    _require(request)
    with database.engine().begin() as conn:
        try:
            return finance_ledger.import_rows(
                conn,
                data.account_id,
                data.source,
                [row.model_dump() for row in data.rows],
            )
        except ValueError:
            raise HTTPException(404, "Finance account not found.") from None


@router.post("/transactions/import/analyze")
def analyze_statement_headers(
    request: Request, data: AnalyzeRequest
) -> dict[str, str | None]:
    """Map unfamiliar CSV headers without sending any row values to a model."""
    _require(request)
    blocked = (
        "account",
        "sort",
        "card",
        "iban",
        "address",
        "postcode",
        "balance",
        "phone",
        "email",
    )
    headers = [
        header
        for header in data.headers
        if not any(term in header.lower() for term in blocked)
    ]
    if not headers:
        raise HTTPException(422, "No safe headers to map.")
    try:
        response = _openrouter(
            {
                "model": "deepseek/deepseek-v4.1-flash",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Map CSV header names to Personal HQ finance fields. "
                            "Return JSON only. Keys: provider_id, date, description, "
                            "merchant, amount, gbp_amount, currency, kind, status, "
                            "category. Values must be one of the supplied header "
                            "names or null. Never invent a header or a row value. "
                            "Do not map account numbers, sort codes, card numbers, "
                            "IBANs, addresses or balances."
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps({"headers": headers}),
                    },
                ],
                "max_tokens": 300,
                "temperature": 0,
            },
            timeout=12,
        )
    except (RuntimeError, ValueError, TypeError):
        raise HTTPException(503, "AI header mapping is not configured.") from None
    message = response.get("choices", [{}])[0].get("message", {})
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise HTTPException(503, "AI header mapping returned no answer.")
    clean = (
        content.strip()
        .removeprefix("```json")
        .removeprefix("```")
        .removesuffix("```")
        .strip()
    )
    try:
        mapping = json.loads(clean)
    except ValueError:
        raise HTTPException(
            503, "AI header mapping returned an invalid answer."
        ) from None
    if not isinstance(mapping, dict):
        raise HTTPException(503, "AI header mapping returned an invalid answer.")
    allowed = {
        "provider_id",
        "date",
        "description",
        "merchant",
        "amount",
        "gbp_amount",
        "currency",
        "kind",
        "status",
        "category",
    }
    supplied = set(headers)
    return {
        key: value if isinstance(value, str) and value in supplied else None
        for key, value in mapping.items()
        if key in allowed
    } | {key: None for key in allowed if key not in mapping}


@router.patch("/transactions/{transaction_id}/annotations")
def annotate_transaction(
    transaction_id: UUID, request: Request, data: AnnotationEdit
) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        row = finance_ledger.annotate(
            conn, transaction_id, data.model_dump(exclude_unset=True)
        )
    if row is None:
        raise HTTPException(404, "Finance transaction not found.")
    return row


@router.put("/budgets/{budget_id}/period")
def set_budget_period(
    budget_id: UUID, request: Request, data: BudgetPeriodEdit
) -> dict[str, Any]:
    _require(request)
    try:
        month = finance_ledger.month_start(data.month)
    except ValueError:
        raise HTTPException(422, "Month must be YYYY-MM.") from None
    with database.engine().begin() as conn:
        budget = (
            conn.execute(
                select(finance_budgets).where(
                    finance_budgets.c.id == budget_id,
                    finance_budgets.c.user_id == OWNER_ID,
                )
            )
            .mappings()
            .one_or_none()
        )
        if budget is None:
            raise HTTPException(404, "Budget not found.")
        existing = (
            conn.execute(
                select(finance_budget_periods).where(
                    finance_budget_periods.c.user_id == OWNER_ID,
                    func.lower(finance_budget_periods.c.category)
                    == budget["category"].lower(),
                    finance_budget_periods.c.month == month,
                )
            )
            .mappings()
            .one_or_none()
        )
        values = {
            "allocation_minor": data.allocation_minor,
            "carry_minor": data.carry_minor,
            "closed_at": datetime.now(UTC) if data.closed else None,
            "updated_at": datetime.now(UTC),
        }
        if existing is None:
            row = (
                conn.execute(
                    finance_budget_periods.insert()
                    .values(
                        user_id=OWNER_ID,
                        category=budget["category"],
                        month=month,
                        **values,
                    )
                    .returning(finance_budget_periods)
                )
                .mappings()
                .one()
            )
        else:
            row = (
                conn.execute(
                    finance_budget_periods.update()
                    .where(finance_budget_periods.c.id == existing["id"])
                    .values(**values)
                    .returning(finance_budget_periods)
                )
                .mappings()
                .one()
            )
    return {
        "id": str(row["id"]),
        "category": row["category"],
        "month": row["month"].isoformat(),
        "allocation_minor": int(row["allocation_minor"]),
        "carry_minor": int(row["carry_minor"]),
        "closed": row["closed_at"] is not None,
        "allocation": finance_ledger.money(int(row["allocation_minor"])),
        "carry": finance_ledger.money(int(row["carry_minor"])),
    }


@router.get("/connections")
def read_connections(request: Request) -> list[dict[str, Any]]:
    _require(request)
    with database.engine().begin() as conn:
        rows = (
            conn.execute(
                select(finance_connections)
                .where(finance_connections.c.user_id == OWNER_ID)
                .order_by(finance_connections.c.created_at.desc())
            )
            .mappings()
            .all()
        )
    return [_connection(row) for row in rows]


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
