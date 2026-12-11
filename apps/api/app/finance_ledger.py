"""Exact-money finance reporting and reconciliation.

All stored and calculated money is integer minor units. Manual entries keep
their existing Numeric amounts and are converted at the reporting boundary.
Imported bank rows are separate from manual rows; the ledger view combines them
without copying either into the other.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import islice
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, func, select

from app.finance_models import (
    finance_accounts,
    finance_budget_periods,
    finance_budgets,
    finance_connections,
    finance_entries,
    finance_transactions,
)
from app.owner import OWNER_ID

RATE = Decimal(100)
CENT = Decimal("0.01")
STALE_AFTER = timedelta(hours=26)


def month_start(value: str | date | None = None) -> date:
    if isinstance(value, date):
        return value.replace(day=1)
    if isinstance(value, str) and value:
        try:
            year, month = value.split("-")[:2]
            return date(int(year), int(month), 1)
        except (TypeError, ValueError):
            raise ValueError("Month must be YYYY-MM.") from None
    today = date.today()
    return date(today.year, today.month, 1)


def month_end(value: date) -> date:
    if value.month == 12:
        return date(value.year, 12, 31)
    return date(value.year, value.month + 1, 1) - timedelta(days=1)


def minor(value: Any) -> int:
    """Convert a Decimal/Numeric/str amount to integer minor units."""
    amount = Decimal(str(value or 0))
    return int((amount * RATE).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def money(value: int) -> str:
    return f"{Decimal(value) / RATE:.2f}"


def _category(value: str | None) -> str:
    return (value or "").strip()


def _key(value: str | None) -> str:
    return _category(value).lower()


def _label(value: str | None) -> str:
    return _category(value) or "Uncategorised"


def _utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return None


def _day(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _window(month: date) -> tuple[date, date]:
    return month, month_end(month)


def _transaction_day(row: Any) -> date | None:
    return _day(row["booked_on"] or row["value_on"])


def _entry_kind(kind: str) -> str:
    return {"expense": "purchase", "income": "income", "saving": "saving"}[kind]


def _transaction(
    row: Any,
    account_names: dict[UUID, tuple[str, str]],
) -> dict[str, Any]:
    account = account_names.get(row["account_id"], ("", ""))
    day = _transaction_day(row)
    booked_on = _day(row["booked_on"])
    value_on = _day(row["value_on"])
    return {
        "id": str(row["id"]),
        "source": "bank",
        "kind": row["kind"],
        "status": row["status"],
        "date": day.isoformat() if day else "",
        "booked_on": booked_on.isoformat() if booked_on else None,
        "value_on": value_on.isoformat() if value_on else "",
        "amount_minor": int(row["amount_minor"]),
        "currency": row["currency"],
        "gbp_minor": int(row["gbp_minor"]),
        "fx_rate": float(row["fx_rate"]) if row["fx_rate"] is not None else None,
        "merchant": row["merchant"] or row["reference"] or "Bank transaction",
        "reference": row["reference"],
        "category": row["category"],
        "note": row["note"],
        "excluded": bool(row["excluded"]),
        "excluded_reason": row["excluded_reason"],
        "review_state": row["review_state"],
        "account_id": str(row["account_id"]),
        "account_name": account[0] or account[1] or "Account",
    }


def _manual(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "source": "manual",
        "kind": _entry_kind(row["kind"]),
        "status": "booked",
        "date": row["occurred_on"].isoformat(),
        "booked_on": row["occurred_on"].isoformat(),
        "value_on": row["occurred_on"].isoformat(),
        "amount_minor": minor(row["amount"]),
        "currency": "GBP",
        "gbp_minor": minor(row["amount"]),
        "fx_rate": None,
        "merchant": row["note"] or row["category"] or "Manual entry",
        "reference": "",
        "category": row["category"],
        "note": row["note"],
        "excluded": False,
        "excluded_reason": "",
        "review_state": "categorised" if row["category"] else "review",
        "account_id": None,
        "account_name": "Manual",
    }


def _account_rows(conn: Connection) -> dict[UUID, tuple[str, str]]:
    rows = conn.execute(
        select(
            finance_accounts.c.id,
            finance_accounts.c.nickname,
            finance_accounts.c.bank_name,
        ).where(
            finance_accounts.c.user_id == OWNER_ID,
            finance_accounts.c.active.is_(True),
        )
    ).all()
    return {row.id: (row.nickname, row.bank_name) for row in rows}


def _manual_for_month(conn: Connection, start: date, end: date) -> list[Any]:
    return list(
        conn.execute(
            select(finance_entries).where(
                finance_entries.c.user_id == OWNER_ID,
                finance_entries.c.occurred_on >= start,
                finance_entries.c.occurred_on <= end,
            )
        )
        .mappings()
        .all()
    )


def _bank_for_month(conn: Connection, start: date, end: date) -> list[Any]:
    day = func.coalesce(
        finance_transactions.c.booked_on, finance_transactions.c.value_on
    )
    return list(
        conn.execute(
            select(finance_transactions).where(
                finance_transactions.c.user_id == OWNER_ID,
                day >= start,
                day <= end,
                finance_transactions.c.excluded.is_(False),
            )
        )
        .mappings()
        .all()
    )


def overview(conn: Connection, month_value: str | date | None = None) -> dict[str, Any]:
    month = month_start(month_value)
    start, end = _window(month)
    budgets = (
        conn.execute(
            select(finance_budgets)
            .where(finance_budgets.c.user_id == OWNER_ID)
            .order_by(func.lower(finance_budgets.c.category))
        )
        .mappings()
        .all()
    )
    periods = {
        _key(row["category"]): row
        for row in conn.execute(
            select(finance_budget_periods).where(
                finance_budget_periods.c.user_id == OWNER_ID,
                finance_budget_periods.c.month == month,
            )
        )
        .mappings()
        .all()
    }
    entries = _manual_for_month(conn, start, end)
    bank = _bank_for_month(conn, start, end)
    account_count = conn.execute(
        select(func.count())
        .select_from(finance_accounts)
        .where(
            finance_accounts.c.user_id == OWNER_ID,
            finance_accounts.c.active.is_(True),
        )
    ).scalar_one()
    connections = (
        conn.execute(
            select(finance_connections).where(
                finance_connections.c.user_id == OWNER_ID,
            )
        )
        .mappings()
        .all()
    )

    spend: dict[str, int] = defaultdict(int)
    pending: dict[str, int] = defaultdict(int)
    income = 0
    savings = 0
    for row in entries:
        amount = minor(row["amount"])
        key = _key(row["category"])
        if row["kind"] == "expense":
            spend[key] += amount
        elif row["kind"] == "income":
            income += amount
        elif row["kind"] == "saving":
            savings += amount
        else:
            raise ValueError(f"Unknown manual kind: {row['kind']}")

    for row in bank:
        amount = int(row["gbp_minor"])
        key = _key(row["category"])
        if row["kind"] in ("purchase", "fee"):
            if row["status"] == "pending":
                pending[key] += amount
            else:
                spend[key] += amount
        elif row["kind"] == "refund":
            if row["status"] == "booked":
                spend[key] -= amount
        elif row["kind"] == "income" and row["status"] == "booked":
            income += amount
        elif row["kind"] == "saving" and row["status"] == "booked":
            savings += amount

    budget_rows = []
    budget_keys: set[str] = set()
    for row in budgets:
        key = _key(row["category"])
        budget_keys.add(key)
        period = periods.get(key)
        limit = (
            int(period["allocation_minor"])
            if period is not None
            else minor(row["monthly_limit"])
        )
        carry = int(period["carry_minor"]) if period is not None else 0
        effective = limit + carry
        booked = spend.get(key, 0)
        pending_amount = pending.get(key, 0)
        remaining = effective - booked
        percent = (booked / effective * 100) if effective else None
        budget_rows.append(
            {
                "id": str(row["id"]),
                "category": row["category"],
                "month": month.isoformat(),
                "limit_minor": limit,
                "carry_minor": carry,
                "effective_limit_minor": effective,
                "booked_minor": booked,
                "pending_minor": pending_amount,
                "remaining_minor": remaining,
                "after_pending_minor": remaining - pending_amount,
                "percent": round(percent, 1) if percent is not None else None,
                "closed": period["closed_at"] is not None if period else False,
                "limit": money(limit),
                "carry": money(carry),
                "effective_limit": money(effective),
                "booked": money(booked),
                "pending": money(pending_amount),
                "remaining": money(remaining),
                "after_pending": money(remaining - pending_amount),
            }
        )

    unbudgeted_keys = set(spend) | set(pending)
    unbudgeted_keys -= budget_keys
    unbudgeted = sum(spend.get(key, 0) for key in unbudgeted_keys)
    total_spend = sum(spend.values())
    total_pending = sum(pending.values())
    total_limits = sum(row["effective_limit_minor"] for row in budget_rows)
    total_remaining = total_limits - total_spend
    last_seen = _utc(max((row["last_seen_at"] for row in bank), default=None))
    last_success = _utc(
        max(
            (row["last_success_at"] for row in connections if row["last_success_at"]),
            default=None,
        )
    )
    last_sync = last_success or last_seen
    connected = any(row["status"] == "active" for row in connections)
    stale = bool(
        connected and last_sync and datetime.now(UTC) - last_sync > STALE_AFTER
    )
    today = date.today()
    days_left = max(0, (end - today).days + 1) if start <= today <= end else 0

    return {
        "month": month.isoformat(),
        "currency": "GBP",
        "account_count": int(account_count),
        "connected": connected,
        "last_sync_at": last_sync.isoformat() if last_sync else None,
        "stale": stale,
        "days_left": days_left,
        "totals": {
            "income_minor": income,
            "spend_minor": total_spend,
            "savings_minor": savings,
            "cash_surplus_minor": income - total_spend,
            "budget_limit_minor": total_limits,
            "remaining_minor": total_remaining,
            "pending_minor": total_pending,
            "after_pending_minor": total_remaining - total_pending,
            "unbudgeted_minor": unbudgeted,
            "income": money(income),
            "spend": money(total_spend),
            "savings": money(savings),
            "cash_surplus": money(income - total_spend),
            "budget_limit": money(total_limits),
            "remaining": money(total_remaining),
            "pending": money(total_pending),
            "after_pending": money(total_remaining - total_pending),
            "unbudgeted": money(unbudgeted),
        },
        "budgets": budget_rows,
        "unbudgeted": sorted(
            (
                {
                    "category": _label(key),
                    "booked_minor": spend.get(key, 0),
                    "pending_minor": pending.get(key, 0),
                    "booked": money(spend.get(key, 0)),
                    "pending": money(pending.get(key, 0)),
                }
                for key in unbudgeted_keys
            ),
            key=lambda row: (-row["booked_minor"], row["category"].lower()),
        ),
    }


def ledger(
    conn: Connection,
    month_value: str | date | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    month = month_start(month_value)
    start, end = _window(month)
    accounts = _account_rows(conn)
    manual = [_manual(row) for row in _manual_for_month(conn, start, end)]
    bank = [_transaction(row, accounts) for row in _bank_for_month(conn, start, end)]
    rows = sorted(
        manual + bank,
        key=lambda row: (row["date"], row["id"]),
        reverse=True,
    )
    total = len(rows)
    return {
        "month": month.isoformat(),
        "total": total,
        "rows": list(islice(rows, offset, offset + limit)),
    }


def import_rows(
    conn: Connection,
    account_id: UUID,
    source: str,
    rows: Iterable[dict[str, Any]],
) -> dict[str, int]:
    account = (
        conn.execute(
            select(finance_accounts).where(
                finance_accounts.c.id == account_id,
                finance_accounts.c.user_id == OWNER_ID,
            )
        )
        .mappings()
        .one_or_none()
    )
    if account is None:
        raise ValueError("Account not found.")
    inserted = updated = skipped = 0
    now = datetime.now(UTC)
    for row in rows:
        provider_id = str(row.get("provider_id") or "").strip()
        value_on = _day(row.get("value_on") or row.get("booked_on"))
        if not provider_id or value_on is None or not row.get("amount_minor"):
            skipped += 1
            continue
        amount_minor = abs(int(row["amount_minor"]))
        gbp_minor = abs(int(row.get("gbp_minor") or amount_minor))
        if amount_minor <= 0 or gbp_minor <= 0:
            skipped += 1
            continue
        booked_on = _day(row.get("booked_on"))
        status = "booked" if row.get("status") == "booked" else "pending"
        kind = str(row.get("kind") or "purchase")
        if kind not in ("purchase", "refund", "income", "saving", "fee", "transfer"):
            skipped += 1
            continue
        currency = str(row.get("currency") or "GBP").upper()[:3]
        existing = (
            conn.execute(
                select(finance_transactions).where(
                    finance_transactions.c.user_id == OWNER_ID,
                    finance_transactions.c.account_id == account_id,
                    finance_transactions.c.provider_id == provider_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if existing is not None:
            conn.execute(
                finance_transactions.update()
                .where(finance_transactions.c.id == existing["id"])
                .values(
                    kind=kind,
                    status=status,
                    booked_on=booked_on,
                    value_on=value_on,
                    amount_minor=amount_minor,
                    currency=currency,
                    gbp_minor=gbp_minor,
                    fx_rate=row.get("fx_rate"),
                    merchant=str(row.get("merchant") or "")[:200],
                    reference=str(row.get("reference") or "")[:200],
                    last_seen_at=now,
                    updated_at=now,
                )
            )
            updated += 1
            continue
        category = str(row.get("category") or "")[:60]
        conn.execute(
            finance_transactions.insert().values(
                user_id=OWNER_ID,
                account_id=account_id,
                provider_id=provider_id,
                kind=kind,
                status=status,
                booked_on=booked_on,
                value_on=value_on,
                amount_minor=amount_minor,
                currency=currency,
                gbp_minor=gbp_minor,
                fx_rate=row.get("fx_rate"),
                merchant=str(row.get("merchant") or "")[:200],
                reference=str(row.get("reference") or "")[:200],
                category=category,
                note=str(row.get("note") or ""),
                review_state="categorised" if category else "new",
                source=source,
                first_seen_at=now,
                last_seen_at=now,
                created_at=now,
                updated_at=now,
            )
        )
        inserted += 1
    return {"inserted": inserted, "updated": updated, "skipped": skipped}


def annotate(
    conn: Connection,
    transaction_id: UUID,
    values: dict[str, Any],
) -> dict[str, Any] | None:
    row = (
        conn.execute(
            select(finance_transactions).where(
                finance_transactions.c.id == transaction_id,
                finance_transactions.c.user_id == OWNER_ID,
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    changes = dict(values)
    if "category" in changes:
        changes["review_state"] = "categorised" if changes["category"] else "review"
    if changes.get("excluded"):
        changes["review_state"] = "excluded"
    changes["updated_at"] = datetime.now(UTC)
    conn.execute(
        finance_transactions.update()
        .where(finance_transactions.c.id == transaction_id)
        .values(**changes)
    )
    account_names = _account_rows(conn)
    return _transaction(
        conn.execute(
            select(finance_transactions).where(
                finance_transactions.c.id == transaction_id
            )
        )
        .mappings()
        .one(),
        account_names,
    )
