"""Read-only Enable Banking sync into the local finance ledger."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.engine import Connection

from app import enable_banking, finance_ledger
from app.finance_models import (
    finance_accounts,
    finance_balances,
    finance_connections,
)
from app.owner import OWNER_ID

BALANCE_KINDS = {
    "CLBD": "booked",
    "ITAV": "available",
    "AVLB": "available",
    "XPCD": "expected",
}
ACCOUNT_KINDS = {
    "CACC": "current",
    "SVGS": "savings",
    "CARD": "credit",
}


class BankSyncError(RuntimeError):
    """A safe sync failure for the connection row."""


def _digits(value: Any) -> str:
    return "".join(character for character in str(value or "") if character.isdigit())


def _date_value(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "")[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _datetime_value(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _minor(value: Any) -> int:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return 0
    return int((amount * 100).quantize(Decimal(1)))


def _text(item: dict[str, Any]) -> str:
    parts = [
        str(item.get("note") or ""),
        str((item.get("bank_transaction_code") or {}).get("description") or ""),
        " ".join(str(part) for part in item.get("remittance_information") or []),
    ]
    return " ".join(parts).lower()


def _merchant(item: dict[str, Any]) -> str:
    for key in ("creditor", "debtor"):
        party = item.get(key)
        if isinstance(party, dict) and str(party.get("name") or "").strip():
            return str(party["name"]).strip()
    for part in item.get("remittance_information") or []:
        if str(part).strip():
            return str(part).strip()
    return "Bank transaction"


def transaction_rows(
    account_hash: str, items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in items:
        status = str(item.get("status") or "").upper()
        if status not in {"BOOK", "PDNG"}:
            continue
        amount = item.get("transaction_amount") or {}
        amount_minor = _minor(amount.get("amount"))
        value_on = _date_value(
            item.get("value_date")
            or item.get("transaction_date")
            or item.get("booking_date")
        )
        if amount_minor == 0 or value_on is None:
            continue
        indicator = str(item.get("credit_debit_indicator") or "").upper()
        text = _text(item)
        if "fee" in text or "charge" in text:
            kind = "fee"
        elif "refund" in text or "reversal" in text or "return" in text:
            kind = "refund"
        else:
            kind = "income" if indicator == "CRDT" else "purchase"
        reference = str(
            item.get("entry_reference")
            or item.get("reference_number")
            or " ".join(str(part) for part in item.get("remittance_information") or [])
            or ""
        )[:200]
        merchant = _merchant(item)[:200]
        currency = str(amount.get("currency") or "GBP").upper()[:3]
        if not reference:
            digest = hashlib.sha256(
                f"{account_hash}|{value_on.isoformat()}|{amount_minor}|{currency}|{merchant}".encode()
            ).hexdigest()[:40]
            provider_id = f"eb-{digest}"
        else:
            provider_id = f"eb-{reference}"[:200]
        booking_on = _date_value(item.get("booking_date"))
        booked_on = (
            booking_on.isoformat()
            if status == "BOOK" and booking_on is not None
            else None
        )
        rows.append(
            {
                "provider_id": provider_id,
                "kind": kind,
                "status": "booked" if status == "BOOK" else "pending",
                "value_on": value_on.isoformat(),
                "booked_on": booked_on,
                "amount_minor": abs(amount_minor),
                "currency": currency,
                "gbp_minor": abs(amount_minor),
                "merchant": merchant,
                "reference": reference,
                "category": "",
            }
        )
    return rows


def _account_hash(account: dict[str, Any]) -> str:
    value = str(account.get("identification_hash") or "").strip()
    if value:
        return value[:200]
    raw = json.dumps(account.get("account_id") or {}, sort_keys=True)
    return f"fallback:{hashlib.sha256(raw.encode('utf-8')).hexdigest()}"[:200]


def _kind(account: dict[str, Any]) -> str:
    code = str(account.get("cash_account_type") or "").upper()
    if code in ACCOUNT_KINDS:
        return ACCOUNT_KINDS[code]
    product = str(account.get("product") or "").lower()
    if "credit" in product:
        return "credit"
    if "saving" in product:
        return "savings"
    return "current"


def upsert_accounts(
    conn: Connection,
    connection_id: UUID,
    bank_name: str,
    session: dict[str, Any],
) -> int:
    accounts = session.get("accounts") or []
    if not isinstance(accounts, list):
        return 0
    saved = 0
    for account in accounts:
        if not isinstance(account, dict):
            continue
        account_hash = _account_hash(account)
        if not account_hash:
            continue
        iban = str((account.get("account_id") or {}).get("iban") or "")
        last4 = _digits(iban)[-4:]
        existing = (
            conn.execute(
                select(finance_accounts).where(
                    finance_accounts.c.user_id == OWNER_ID,
                    finance_accounts.c.provider_account_hash == account_hash,
                )
            )
            .mappings()
            .one_or_none()
        )
        values = {
            "connection_id": connection_id,
            "provider_account_hash": account_hash,
            "bank_name": bank_name[:80],
            "masked_id": f"•••• {last4}" if last4 else "",
            "account_last4": last4,
            "iban_last4": last4,
            "currency": str(account.get("currency") or "GBP").upper()[:3],
            "kind": _kind(account),
            "active": True,
            "updated_at": datetime.now(UTC),
        }
        if existing:
            conn.execute(
                update(finance_accounts)
                .where(finance_accounts.c.id == existing["id"])
                .values(**values)
            )
        else:
            conn.execute(
                finance_accounts.insert().values(
                    user_id=OWNER_ID,
                    nickname=str(
                        account.get("name")
                        or account.get("product")
                        or bank_name
                        or "Bank account"
                    )[:80],
                    **values,
                )
            )
        saved += 1
    return saved


def _balances(
    conn: Connection,
    account_id: UUID,
    items: list[dict[str, Any]],
    now: datetime,
) -> int:
    saved = 0
    for item in items:
        kind = BALANCE_KINDS.get(str(item.get("balance_type") or "").upper())
        amount = item.get("balance_amount") or {}
        if not kind:
            continue
        amount_minor = _minor(amount.get("amount"))
        conn.execute(
            delete(finance_balances).where(
                finance_balances.c.user_id == OWNER_ID,
                finance_balances.c.account_id == account_id,
                finance_balances.c.type == kind,
            )
        )
        conn.execute(
            finance_balances.insert().values(
                user_id=OWNER_ID,
                account_id=account_id,
                type=kind,
                amount_minor=amount_minor,
                currency=str(amount.get("currency") or "GBP").upper()[:3],
                as_of=_date_value(item.get("reference_date")),
                fetched_at=now,
            )
        )
        saved += 1
    return saved


def sync_connection(
    conn: Connection,
    connection_id: UUID,
    config: enable_banking.Settings | None = None,
) -> dict[str, int]:
    connection = (
        conn.execute(
            select(finance_connections).where(
                finance_connections.c.id == connection_id,
                finance_connections.c.user_id == OWNER_ID,
            )
        )
        .mappings()
        .one_or_none()
    )
    if connection is None:
        raise BankSyncError("Bank connection not found.")
    if connection["status"] != "active":
        raise BankSyncError("This bank connection is not active.")
    session_id = enable_banking.decrypt_session(connection["session_ref"], config)
    session = enable_banking.get_session(session_id, config)
    status = str(session.get("status") or "").upper()
    if status != "AUTHORIZED":
        conn.execute(
            update(finance_connections)
            .where(finance_connections.c.id == connection_id)
            .values(
                status="expired" if status == "EXPIRED" else "error",
                last_error="The bank consent is no longer active.",
                updated_at=datetime.now(UTC),
            )
        )
        raise BankSyncError("The bank consent needs to be renewed.")

    now = datetime.now(UTC)
    expires = _datetime_value((session.get("access") or {}).get("valid_until"))
    local_accounts = (
        conn.execute(
            select(finance_accounts).where(
                finance_accounts.c.user_id == OWNER_ID,
                finance_accounts.c.connection_id == connection_id,
            )
        )
        .mappings()
        .all()
    )
    by_hash = {
        row["provider_account_hash"]: row
        for row in local_accounts
        if row["provider_account_hash"]
    }
    uids: dict[str, str] = {}
    for item in session.get("accounts_data") or []:
        if isinstance(item, dict) and item.get("identification_hash"):
            uids[str(item["identification_hash"])] = str(item.get("uid") or "")
    transaction_count = 0
    balance_count = 0
    last_success = connection["last_success_at"]
    first_sync = last_success is None
    today = now.date()
    for account_hash, account in by_hash.items():
        uid = uids.get(account_hash)
        if not uid:
            continue
        balance_count += _balances(
            conn,
            account["id"],
            enable_banking.account_balances(uid, config),
            now,
        )
        if first_sync:
            date_from = (today - timedelta(days=90)).isoformat()
            strategy = "longest"
        else:
            date_from = (last_success.date() - timedelta(days=7)).isoformat()
            strategy = None
        rows: list[dict[str, Any]] = []
        continuation: str | None = None
        for _ in range(100):
            page = enable_banking.account_transactions(
                uid,
                date_from=date_from,
                date_to=today.isoformat(),
                continuation_key=continuation,
                strategy=strategy,
                config=config,
            )
            items = page.get("transactions") or []
            if isinstance(items, list):
                rows.extend(item for item in items if isinstance(item, dict))
            continuation = str(page.get("continuation_key") or "") or None
            if not continuation:
                break
        transaction_count += int(
            finance_ledger.import_rows(
                conn,
                account["id"],
                "enable_banking",
                transaction_rows(account_hash, rows),
            )["inserted"]
        )
    conn.execute(
        update(finance_connections)
        .where(finance_connections.c.id == connection_id)
        .values(
            status="active",
            expires_at=expires or connection["expires_at"],
            last_sync_at=now,
            last_success_at=now,
            last_error="",
            updated_at=now,
        )
    )
    return {
        "accounts": len(by_hash),
        "balances": balance_count,
        "transactions": transaction_count,
    }
