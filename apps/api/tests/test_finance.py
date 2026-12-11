import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.pool import StaticPool

from app import database, enable_banking, owner
from app.finance_models import finance_accounts, finance_connections
from app.main import app

write = {
    "Origin": "http://localhost:3000",
    "X-HQ-Request": "1",
    "Content-Type": "application/json",
}


def build() -> tuple[Engine, str]:
    db = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    owner.metadata.create_all(db)
    token = secrets.token_urlsafe(32)
    with db.begin() as conn:
        conn.execute(owner.access.insert().values(id=1, failures=0))
        conn.execute(
            owner.account.insert().values(
                id=1,
                username="owner",
                password_hash="x",
                display_name="Owner",
                theme="dark",
                locale="en-GB",
                timezone="Europe/London",
            )
        )
        conn.execute(
            owner.sessions.insert().values(
                digest=owner.digest(token),
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
    return db, token


def client(db: Engine, token: str | None = None) -> TestClient:
    c = TestClient(app, base_url="http://localhost")
    if token:
        c.cookies.set("hq_session", token)
    return c


def test_finance_crud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        owner_client = client(db, token)
        assert client(db).get("/api/finance").status_code == 401

        entry = owner_client.post(
            "/api/finance/entries",
            headers=write,
            json={
                "kind": "expense",
                "amount": 12.5,
                "category": "Food",
                "note": "Lunch",
                "occurred_on": "2026-12-10",
            },
        )
        assert entry.status_code == 201, entry.text
        assert entry.json()["amount"] == 12.5

        budget = owner_client.post(
            "/api/finance/budgets",
            headers=write,
            json={"category": "Food", "monthly_limit": 200},
        )
        assert budget.status_code == 201
        assert (
            owner_client.post(
                "/api/finance/budgets",
                headers=write,
                json={"category": "food", "monthly_limit": 100},
            ).status_code
            == 409
        )

        goal = owner_client.post(
            "/api/finance/goals",
            headers=write,
            json={"name": "Trip", "target_amount": 1000, "saved_amount": 100},
        )
        assert goal.status_code == 201
        goal_id = goal.json()["id"]
        updated = owner_client.patch(
            f"/api/finance/goals/{goal_id}",
            headers=write,
            json={"saved_amount": 250},
        )
        assert updated.json()["saved_amount"] == 250

        data = owner_client.get("/api/finance").json()
        assert len(data["entries"]) == 1
        assert data["budgets"][0]["category"] == "Food"
        assert data["goals"][0]["saved_amount"] == 250

        assert owner_client.delete(
            f"/api/finance/entries/{entry.json()['id']}", headers=write
        ).json() == {"deleted": True}
        assert owner_client.get("/api/finance").json()["entries"] == []


def test_finance_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        owner_client = client(db, token)
        assert (
            owner_client.post(
                "/api/finance/entries",
                headers=write,
                json={"kind": "expense", "amount": 0, "occurred_on": "2026-12-10"},
            ).status_code
            == 422
        )
        assert (
            owner_client.post(
                "/api/finance/goals",
                headers=write,
                json={"name": "Bad", "target_amount": 0},
            ).status_code
            == 422
        )


def account(c: TestClient) -> dict[str, Any]:
    response = c.post(
        "/api/finance/accounts",
        headers=write,
        json={"bank_name": "Revolut", "nickname": "Revolut", "currency": "GBP"},
    )
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def imported(
    c: TestClient, account_id: str, rows: list[dict[str, Any]]
) -> dict[str, Any]:
    response = c.post(
        "/api/finance/transactions/import",
        headers=write,
        json={"account_id": account_id, "source": "csv", "rows": rows},
    )
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


def row(
    provider_id: str, amount: int, kind: str = "purchase", status: str = "booked"
) -> dict[str, Any]:
    return {
        "provider_id": provider_id,
        "kind": kind,
        "status": status,
        "value_on": "2026-12-10",
        "booked_on": "2026-12-10" if status == "booked" else None,
        "amount_minor": amount,
        "currency": "GBP",
        "merchant": "Test merchant",
        "reference": provider_id,
        "category": "groceries",
    }


def test_booked_pending_refund_and_repeat_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        acct = account(c)
        assert (
            c.post(
                "/api/finance/budgets",
                headers=write,
                json={"category": "Groceries", "monthly_limit": 250},
            ).status_code
            == 201
        )
        first = imported(
            c,
            acct["id"],
            [
                row("booked-120", 12000),
                row("refund-10", 1000, "refund"),
                row("pending-15", 1500, status="pending"),
            ],
        )
        assert first == {"inserted": 3, "updated": 0, "skipped": 0}

        overview = c.get("/api/finance/overview?month=2026-12").json()
        budget = overview["budgets"][0]
        assert budget["booked_minor"] == 11000
        assert budget["pending_minor"] == 1500
        assert budget["remaining_minor"] == 14000
        assert budget["after_pending_minor"] == 12500
        assert budget["percent"] == 44.0
        assert overview["totals"]["spend_minor"] == 11000
        assert overview["totals"]["pending_minor"] == 1500

        again = imported(
            c,
            acct["id"],
            [
                row("booked-120", 12000),
                row("refund-10", 1000, "refund"),
                row("pending-15", 1500, status="pending"),
            ],
        )
        assert again == {"inserted": 0, "updated": 3, "skipped": 0}
        assert (
            c.get("/api/finance/overview?month=2026-12").json()["budgets"][0][
                "booked_minor"
            ]
            == 11000
        )

        settled = imported(
            c,
            acct["id"],
            [row("pending-15", 1500, status="booked")],
        )
        assert settled == {"inserted": 0, "updated": 1, "skipped": 0}
        budget = c.get("/api/finance/overview?month=2026-12").json()["budgets"][0]
        assert budget["booked_minor"] == 12500
        assert budget["pending_minor"] == 0
        assert budget["remaining_minor"] == 12500
        assert budget["after_pending_minor"] == 12500


def test_reimport_preserves_local_annotations(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        acct = account(c)
        imported(c, acct["id"], [row("merchant-1", 4000)])
        transaction = c.get("/api/finance/transactions?month=2026-12").json()["rows"][0]
        response = c.patch(
            f"/api/finance/transactions/{transaction['id']}/annotations",
            headers=write,
            json={"category": "Dining", "note": "Lunch with Sam"},
        )
        assert response.status_code == 200
        assert response.json()["category"] == "Dining"
        assert response.json()["review_state"] == "categorised"

        imported(c, acct["id"], [row("merchant-1", 4500)])
        transaction = c.get("/api/finance/transactions?month=2026-12").json()["rows"][0]
        assert transaction["category"] == "Dining"
        assert transaction["note"] == "Lunch with Sam"
        assert transaction["amount_minor"] == 4500


def test_budget_period_overrides_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        budget = c.post(
            "/api/finance/budgets",
            headers=write,
            json={"category": "Groceries", "monthly_limit": 200},
        ).json()
        assert (
            c.put(
                f"/api/finance/budgets/{budget['id']}/period",
                headers=write,
                json={
                    "month": "2026-12",
                    "allocation_minor": 25000,
                    "carry_minor": 1000,
                    "closed": False,
                },
            ).status_code
            == 200
        )
        row = c.get("/api/finance/overview?month=2026-12").json()["budgets"][0]
        assert row["limit_minor"] == 25000
        assert row["carry_minor"] == 1000
        assert row["effective_limit_minor"] == 26000
        assert (
            c.get("/api/finance/overview?month=2027-01").json()["budgets"][0][
                "effective_limit_minor"
            ]
            == 20000
        )


def test_manual_and_bank_rows_combine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        acct = account(c)
        assert (
            c.post(
                "/api/finance/entries",
                headers=write,
                json={
                    "kind": "expense",
                    "amount": 12.5,
                    "category": "Groceries",
                    "occurred_on": "2026-12-09",
                },
            ).status_code
            == 201
        )
        imported(c, acct["id"], [row("bank-1", 4000)])
        overview = c.get("/api/finance/overview?month=2026-12").json()
        assert overview["totals"]["spend_minor"] == 5250
        ledger = c.get("/api/finance/transactions?month=2026-12").json()
        assert ledger["total"] == 2
        assert {entry["source"] for entry in ledger["rows"]} == {"manual", "bank"}


def test_account_details_are_masked_and_editable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        created = c.post(
            "/api/finance/accounts",
            headers=write,
            json={
                "bank_name": "Lloyds",
                "nickname": "Lloyds current",
                "holder_name": "Toni Example",
                "sort_code": "12-34-56",
                "account_number": "12345678",
                "currency": "GBP",
                "kind": "current",
            },
        )
        assert created.status_code == 201, created.text
        account = created.json()
        assert account["sort_code"] == "123456"
        assert account["account_last4"] == "5678"
        assert account["masked_id"] == "•••• 5678"
        assert account["holder_name"] == "Toni Example"

        updated = c.patch(
            f"/api/finance/accounts/{account['id']}",
            headers=write,
            json={"nickname": "Lloyds joint", "account_number": "87654321"},
        )
        assert updated.status_code == 200
        assert updated.json()["nickname"] == "Lloyds joint"
        assert updated.json()["account_last4"] == "4321"


def test_ai_header_mapping_only_sends_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        with patch("app.finance._openrouter") as openrouter:
            openrouter.return_value = {
                "choices": [
                    {"message": {"content": '{"date":"Booked","amount":"Value"}'}}
                ]
            }
            response = c.post(
                "/api/finance/transactions/import/analyze",
                headers=write,
                json={"headers": ["Booked", "Value", "Account number"]},
            )
            assert response.status_code == 200, response.text
            assert response.json()["date"] == "Booked"
            assert response.json()["amount"] == "Value"
            payload = openrouter.call_args.args[0]
            body = payload["messages"][1]["content"]
            assert "Booked" in body
            assert "Tesco" not in body
            assert "account number" not in body.lower()

        with patch("app.finance._openrouter", side_effect=RuntimeError()):
            assert (
                c.post(
                    "/api/finance/transactions/import/analyze",
                    headers=write,
                    json={"headers": ["Booked", "Value"]},
                ).status_code
                == 503
            )


def test_deleting_an_account_removes_its_imported_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        acct = account(c)
        imported(c, acct["id"], [row("account-delete-1", 1000)])
        assert c.get("/api/finance/transactions?month=2026-12").json()["total"] == 1
        assert c.delete(
            f"/api/finance/accounts/{acct['id']}", headers=write
        ).json() == {"deleted": True}
        assert c.get("/api/finance/transactions?month=2026-12").json()["total"] == 0
        assert c.get("/api/finance/accounts").json() == []


def test_enable_banking_connect_callback_and_sync(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    monkeypatch.setenv("HQ_WEB_ORIGIN", "http://localhost:3000")
    db, token = build()
    settings = enable_banking.Settings(
        app_id="app-id",
        private_key_file="/tmp/key.pem",
        redirect_url="http://localhost:3000/api/finance/connections/callback",
        session_key_file="/tmp/session.key",
        enabled=True,
        interval_hours=12,
    )
    session = {
        "session_id": "session-id",
        "status": "AUTHORIZED",
        "accounts": [
            {
                "uid": "uid-1",
                "identification_hash": "hash-1",
                "account_id": {"iban": "GB33BUKB20201555555555"},
                "name": "Mock current",
                "currency": "GBP",
                "cash_account_type": "CACC",
            }
        ],
        "accounts_data": [{"uid": "uid-1", "identification_hash": "hash-1"}],
        "aspsp": {"name": "Mock ASPSP", "country": "FI"},
        "access": {"valid_until": "2027-01-01T00:00:00Z"},
    }
    transaction = {
        "status": "BOOK",
        "credit_debit_indicator": "DBIT",
        "transaction_amount": {"amount": "12.34", "currency": "GBP"},
        "booking_date": "2026-02-03",
        "value_date": "2026-02-02",
        "entry_reference": "tx-1",
        "creditor": {"name": "Cafe"},
    }
    monkeypatch.setattr(enable_banking, "settings", lambda: settings)
    monkeypatch.setattr(enable_banking, "configured", lambda config=None: True)
    monkeypatch.setattr(
        enable_banking, "require_configured", lambda config=None: settings
    )
    monkeypatch.setattr(enable_banking, "state", lambda: "fixed-state")
    monkeypatch.setattr(
        enable_banking,
        "state_hash",
        lambda value: hashlib.sha256(value.encode()).hexdigest(),
    )
    monkeypatch.setattr(
        enable_banking,
        "application",
        lambda config=None: {
            "environment": "SANDBOX",
            "countries": ["FI"],
            "name": "Personal HQ",
        },
    )
    monkeypatch.setattr(
        enable_banking,
        "aspsps",
        lambda country, config=None: [
            {
                "name": "Mock ASPSP",
                "country": "FI",
                "maximum_consent_validity": 86400,
            }
        ],
    )
    monkeypatch.setattr(
        enable_banking,
        "start_authorization",
        lambda **kwargs: {"url": "https://auth.example/start"},
    )
    monkeypatch.setattr(
        enable_banking, "authorize_session", lambda code, config=None: session
    )
    monkeypatch.setattr(
        enable_banking, "encrypt_session", lambda value, config=None: "encrypted"
    )
    monkeypatch.setattr(
        enable_banking, "decrypt_session", lambda value, config=None: "session-id"
    )
    monkeypatch.setattr(
        enable_banking, "get_session", lambda value, config=None: session
    )
    monkeypatch.setattr(
        enable_banking,
        "account_balances",
        lambda uid, config=None: [
            {
                "balance_type": "CLBD",
                "balance_amount": {"amount": "10.00", "currency": "GBP"},
                "reference_date": "2026-02-03",
            }
        ],
    )
    monkeypatch.setattr(
        enable_banking,
        "account_transactions",
        lambda uid, **kwargs: {"transactions": [transaction]},
    )
    monkeypatch.setattr(
        enable_banking, "delete_session", lambda value, config=None: None
    )

    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        started = c.post(
            "/api/finance/connections/start",
            headers=write,
            json={"bank_name": "Mock ASPSP", "country": "FI"},
        )
        assert started.status_code == 201, started.text
        assert started.json()["url"] == "https://auth.example/start"
        connection_id = started.json()["connection_id"]
        callback = c.get(
            "/api/finance/connections/callback?code=code&state=fixed-state",
            follow_redirects=False,
        )
        assert callback.status_code == 303
        assert callback.headers["location"] == "http://localhost:3000/#/finance"
        with db.begin() as conn:
            connection = (
                conn.execute(
                    select(finance_connections).where(
                        finance_connections.c.id == UUID(connection_id)
                    )
                )
                .mappings()
                .one()
            )
            linked = (
                conn.execute(
                    select(finance_accounts).where(
                        finance_accounts.c.provider_account_hash == "hash-1"
                    )
                )
                .mappings()
                .one()
            )
        assert connection["status"] == "active"
        assert connection["session_ref"] == "encrypted"
        assert linked["iban_last4"] == "5555"
        data = c.get("/api/finance?month=2026-02").json()
        assert data["bank_sync_enabled"] is True
        assert len(data["connections"]) == 1
        rows = c.get("/api/finance/transactions?month=2026-02").json()["rows"]
        assert len(rows) == 1
        assert rows[0]["merchant"] == "Cafe"
        synced = c.post(f"/api/finance/connections/{connection_id}/sync", headers=write)
        assert synced.status_code == 200, synced.text
        assert synced.json()["synced"]["accounts"] == 1


def test_validation_errors_name_the_field(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        amount = c.post(
            "/api/finance/entries",
            headers=write,
            json={
                "kind": "expense",
                "amount": 0,
                "category": "Food",
                "occurred_on": "2026-12-10",
            },
        )
        assert amount.status_code == 422
        assert "amount" in amount.json()["detail"]
        dates = c.post(
            "/api/travel/trips",
            headers=write,
            json={
                "name": "Madrid and Seville",
                "start_date": "2026-06-10",
                "end_date": "2026-06-01",
            },
        )
        assert dates.status_code == 422
        assert "end_date" in dates.json()["detail"]
        visa = c.post(
            "/api/travel/trips",
            headers=write,
            json={
                "name": "Madrid and Seville",
                "start_date": "2026-06-01",
                "end_date": "2026-06-08",
                "visa_status": "unverified",
            },
        )
        assert visa.status_code == 422
        assert "visa_status" in visa.json()["detail"]
