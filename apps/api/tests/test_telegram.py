import email.message
import io
import secrets
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import cast
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, select
from sqlalchemy.pool import StaticPool

from app import database, finance_ledger, finance_statements, owner, telegram
from app.endeavours import checkins, endeavour_items, ensure_general
from app.main import app
from app.owner import OWNER_ID
from app.telegram import telegram_messages, telegram_state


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
                timezone="UTC",
            )
        )
        conn.execute(
            owner.sessions.insert().values(
                digest=owner.digest(token),
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
        conn.execute(telegram_state.insert().values(id=1, update_id=0))
    return db, token


def commitment(conn: Connection, name: str, target: int = 2) -> UUID:
    general = ensure_general(conn)
    conn.execute(
        endeavour_items.insert().values(
            user_id=OWNER_ID,
            endeavour_id=general["id"],
            kind="commitment",
            name=name,
            times_per_week=target,
            status="active",
        )
    )
    return cast(
        UUID,
        conn.execute(
            select(endeavour_items.c.id).where(endeavour_items.c.name == name)
        ).scalar_one(),
    )


def test_tables_store_messages_and_state() -> None:
    db, _ = build()
    with db.begin() as conn:
        conn.execute(
            telegram_messages.insert().values(chat_id=123, role="user", content="Hello")
        )
        row = conn.execute(select(telegram_messages)).mappings().one()
        assert row["role"] == "user"
        assert conn.scalar(select(telegram_state.c.update_id)) == 0


def test_reminders_send_only_unmet_commitments(monkeypatch: pytest.MonkeyPatch) -> None:
    db, _ = build()
    monkeypatch.setenv("HQ_TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setenv("HQ_TELEGRAM_CHAT_ID", "123")
    today = datetime.now(UTC).date()
    with db.begin() as conn:
        item_id = commitment(conn, "Walk", 2)
        conn.execute(
            checkins.insert().values(
                user_id=OWNER_ID, endeavour_id=item_id, completed_on=today
            )
        )
    sent_messages: list[str] = []
    with (
        patch.object(database, "engine", return_value=db),
        patch.object(
            telegram, "send_message", lambda chat, text: sent_messages.append(text)
        ),
    ):
        sent, count = telegram.send_commitment_reminders()
    assert sent is True
    assert count == 1
    assert "Walk — 1/2" in sent_messages[0]


def test_reminders_skip_when_all_met(monkeypatch: pytest.MonkeyPatch) -> None:
    db, _ = build()
    monkeypatch.setenv("HQ_TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setenv("HQ_TELEGRAM_CHAT_ID", "123")
    today = datetime.now(UTC).date()
    with db.begin() as conn:
        item_id = commitment(conn, "Read", 1)
        conn.execute(
            checkins.insert().values(
                user_id=OWNER_ID, endeavour_id=item_id, completed_on=today
            )
        )
    with (
        patch.object(database, "engine", return_value=db),
        patch.object(telegram, "send_message") as send,
    ):
        sent, count = telegram.send_commitment_reminders()
    assert sent is False
    assert count == 0
    send.assert_not_called()


def test_chat_returns_the_model_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    db, _ = build()
    payload = {
        "choices": [{"message": {"role": "assistant", "content": "Hello there"}}]
    }
    with (
        patch.object(database, "engine", return_value=db),
        patch.object(telegram, "_openrouter", return_value=payload),
    ):
        assert telegram._chat(123, "Hi") == "Hello there"


def test_owner_update_is_stored_and_foreign_chat_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, _ = build()
    monkeypatch.setenv("HQ_TELEGRAM_CHAT_ID", "123")
    with (
        patch.object(database, "engine", return_value=db),
        patch.object(telegram, "_chat", return_value="Answer") as chat,
        patch.object(telegram, "send_message") as send,
    ):
        telegram._handle_update(
            {"update_id": 4, "message": {"chat": {"id": 123}, "text": "Hi"}}
        )
        telegram._handle_update(
            {"update_id": 5, "message": {"chat": {"id": 999}, "text": "Sneak"}}
        )
    assert chat.call_count == 1
    assert send.call_args.args[0] == 123
    with db.begin() as conn:
        rows = conn.execute(select(telegram_messages)).mappings().all()
        assert [row["role"] for row in rows] == ["user", "assistant"]
        assert conn.scalar(select(telegram_state.c.update_id)) == 5


def test_reminder_route_requires_the_ai_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HQ_AI_TOKEN", "ai-token")
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, _ = build()
    write = {
        "Origin": "http://localhost:3000",
        "X-HQ-Request": "1",
        "Content-Type": "application/json",
    }
    with (
        patch.object(database, "engine", return_value=db),
        patch.object(telegram, "send_commitment_reminders", return_value=(True, 1)),
    ):
        client = TestClient(app, base_url="http://localhost")
        assert (
            client.post("/api/automation/reminders", headers=write).status_code == 401
        )
        response = client.post(
            "/api/automation/reminders",
            headers={**write, "Authorization": "Bearer ai-token"},
        )
    assert response.status_code == 200
    assert response.json() == {"sent": True, "count": 1}


def test_chat_executes_tool_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    db, _ = build()
    first = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {"name": "due_tasks", "arguments": "{}"},
                        }
                    ],
                }
            }
        ]
    }
    second = {
        "choices": [{"message": {"role": "assistant", "content": "Nothing due."}}]
    }
    with (
        patch.object(database, "engine", return_value=db),
        patch.object(telegram, "_openrouter", side_effect=[first, second]),
        patch.object(telegram, "_execute", return_value={"tasks": []}) as execute,
    ):
        assert telegram._chat(123, "What is due?") == "Nothing due."
    execute.assert_called_once_with("due_tasks", {})


def test_telegram_exposes_life_travel_and_read_only_finance() -> None:
    names = {tool["function"]["name"] for tool in telegram.TOOLS}
    assert {
        "list_trips",
        "create_trip",
        "update_trip",
        "get_finance_overview",
        "search_finance_transactions",
    } <= names
    system = telegram._system()
    assert "Life & Travel" in system
    assert "read-only" in system


def test_telegram_travel_and_finance_tools_call_the_live_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str, dict[str, object] | None]] = []

    def fake(
        method: str, path: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        calls.append((method, path, payload))
        return {}

    monkeypatch.setattr(telegram, "_hq", fake)
    telegram._execute("list_trips", {})
    telegram._execute("create_trip", {"name": "Lisbon"})
    telegram._execute("update_trip", {"trip_id": "trip-1", "name": "Lisbon 2"})
    telegram._execute("get_finance_overview", {"month": "2026-02"})
    telegram._execute(
        "search_finance_transactions", {"query": "Tesco", "month": "2026-02"}
    )
    assert calls[0] == ("GET", "/api/ai/travel/trips", None)
    assert calls[1] == ("POST", "/api/ai/travel/trips", {"name": "Lisbon"})
    assert calls[2] == (
        "PATCH",
        "/api/ai/travel/trips/trip-1",
        {"name": "Lisbon 2"},
    )
    assert calls[3] == ("GET", "/api/ai/finance/overview?month=2026-02", None)
    assert calls[4][0] == "GET"
    assert "query=Tesco" in calls[4][1]
    assert "month=2026-02" in calls[4][1]


def test_hq_keeps_the_field_validation_detail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = (
        b'{"detail":"end_date: end_date must be on or after start_date.",'
        b'"errors":[{"field":"end_date","message":"wrong order"}]}'
    )
    error = urllib.error.HTTPError(
        "http://hq/api/ai/travel/trips",
        422,
        "Unprocessable Entity",
        email.message.Message(),
        io.BytesIO(body),
    )
    with patch.object(urllib.request, "urlopen", side_effect=error):
        result = telegram._hq("POST", "/api/ai/travel/trips", {"name": "Trip"})
    assert "end_date" in result["detail"]
    assert result["errors"][0]["field"] == "end_date"


def test_missing_tool_arguments_return_a_safe_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(telegram, "_hq", lambda *args, **kwargs: {})
    assert telegram._execute("search", {}) == {"error": "query is required."}
    assert telegram._execute("update_trip", {}) == {"error": "trip_id is required."}
    assert telegram._execute("check_in", {}) == {"error": "item_id is required."}


def test_statement_rows_are_idempotent() -> None:
    db, _ = build()
    parsed = finance_statements.parse_csv(
        (
            b"Type,Started Date,Completed Date,Description,Amount,Currency,State\n"
            b"Card Payment,2026-02-01 10:00:00,2026-02-01 10:00:01,Coffee,-3.50,GBP,COMPLETED\n"
            b"Topup,2026-02-02 10:00:00,2026-02-02 10:00:01,Top up,10.00,GBP,COMPLETED\n"
        ),
        "revolut.csv",
    )
    with db.begin() as conn:
        account = telegram._account_for_statement(conn, "Revolut", "GBP", "", "")
        first = finance_ledger.import_rows(conn, account["id"], "csv", parsed.rows)
    with db.begin() as conn:
        account = telegram._account_for_statement(conn, "Revolut", "GBP", "", "")
        second = finance_ledger.import_rows(conn, account["id"], "csv", parsed.rows)
    assert first["inserted"] == 2
    assert second["inserted"] == 0
    assert second["updated"] == 2


def test_document_update_is_stored_and_answered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, _ = build()
    monkeypatch.setenv("HQ_TELEGRAM_CHAT_ID", "123")
    with (
        patch.object(database, "engine", return_value=db),
        patch.object(
            telegram, "_import_document", return_value="Imported 2 rows."
        ) as import_document,
        patch.object(telegram, "send_message") as send,
    ):
        telegram._handle_update(
            {
                "update_id": 9,
                "message": {
                    "chat": {"id": 123},
                    "caption": "Revolut",
                    "document": {"file_name": "revolut.csv"},
                },
            }
        )
    import_document.assert_called_once()
    send.assert_called_once_with(123, "Imported 2 rows.")
    with db.begin() as conn:
        rows = conn.execute(select(telegram_messages)).mappings().all()
    assert [row["role"] for row in rows] == ["user", "assistant"]
    assert "revolut.csv" in rows[0]["content"]


def test_import_document_parses_and_writes_transactions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, _ = build()
    csv_bytes = (
        b"Type,Started Date,Completed Date,Description,Amount,Currency,State\n"
        b"Card Payment,2026-02-01 10:00:00,2026-02-01 10:00:01,Coffee,-3.50,GBP,COMPLETED\n"
    )
    monkeypatch.setattr(
        telegram,
        "_download_document",
        lambda document: (csv_bytes, "revolut.csv"),
    )
    with patch.object(database, "engine", return_value=db):
        answer = telegram._import_document({"file_name": "revolut.csv"}, "")
    assert "1 new" in answer
    assert "Revolut" in answer
