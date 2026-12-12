"""Telegram bot, conversation history and commitment reminders."""

import asyncio
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    String,
    Table,
    Text,
    Uuid,
    func,
    select,
)

from app import ai, database, finance_ledger, finance_statements
from app.endeavours import checkins, endeavour_items, local_today, week_start, zone_of
from app.finance_models import finance_accounts
from app.owner import OWNER_ID, metadata
from app.reports import _openrouter

stamp = DateTime(timezone=True)

telegram_messages = Table(
    "telegram_messages",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("chat_id", BigInteger, nullable=False),
    Column("role", String(16), nullable=False),
    Column("content", Text, nullable=False),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    CheckConstraint(
        "role IN ('user','assistant')", name="telegram_messages_role_check"
    ),
)
Index(
    "telegram_messages_chat_idx",
    telegram_messages.c.chat_id,
    telegram_messages.c.created_at,
)

telegram_state = Table(
    "telegram_state",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("update_id", BigInteger, nullable=False, default=0),
    CheckConstraint("id = 1", name="telegram_state_single"),
)

router = APIRouter(prefix="/api/automation")
log = logging.getLogger("personal_hq.telegram")

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "due_tasks",
            "description": "List open tasks due today or overdue with breadcrumbs.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "this_week",
            "description": "List commitments with this week's count, target and streak.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_tree",
            "description": "Return every Endeavour container and its item tree.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search",
            "description": "Search active Endeavours and items by name.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_item",
            "description": "Read one item with its parent, children, progress and commitment state.",
            "parameters": {
                "type": "object",
                "properties": {"item_id": {"type": "string"}},
                "required": ["item_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_notes",
            "description": "Search notes by title, tags and body.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_item",
            "description": "Create an item in an Endeavour. Ask the owner before calling.",
            "parameters": {
                "type": "object",
                "properties": {
                    "endeavour_id": {"type": "string"},
                    "kind": {
                        "type": "string",
                        "enum": ["goal", "project", "milestone", "task", "commitment"],
                    },
                    "name": {"type": "string"},
                    "parent_item_id": {"type": "string"},
                    "description": {"type": "string"},
                    "due_at": {"type": "string"},
                    "times_per_week": {"type": "integer"},
                },
                "required": ["endeavour_id", "kind", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_item",
            "description": "Edit an item. Send only the fields that change. Ask before structural changes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {"type": "string"},
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "status": {"type": "string", "enum": ["active", "paused", "done"]},
                    "priority": {"type": "integer"},
                    "due_at": {"type": "string"},
                    "times_per_week": {"type": "integer"},
                },
                "required": ["item_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_in",
            "description": "Check in a commitment for today.",
            "parameters": {
                "type": "object",
                "properties": {"item_id": {"type": "string"}},
                "required": ["item_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_note",
            "description": "Create a note. Show the title and body and ask first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "endeavour_id": {"type": "string"},
                    "item_id": {"type": "string"},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_trips",
            "description": "List live trips and social plans with dates, travellers, visa state, documents and itinerary. Use this for Life & Travel questions.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_trip",
            "description": "Create a trip or social plan. Show the full plan and ask the owner before calling.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "kind": {"type": "string", "enum": ["trip", "social"]},
                    "destination": {"type": "string"},
                    "start_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "end_date": {
                        "type": "string",
                        "description": "YYYY-MM-DD, on or after start_date",
                    },
                    "travelers": {"type": "string"},
                    "visa_status": {
                        "type": "string",
                        "enum": [
                            "not_needed",
                            "not_started",
                            "submitted",
                            "approved",
                        ],
                    },
                    "documents": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Document or task labels",
                    },
                    "itinerary": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "day": {"type": "string"},
                                "title": {"type": "string"},
                                "note": {"type": "string"},
                            },
                            "required": ["title"],
                        },
                    },
                    "notes": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_trip",
            "description": "Edit a trip or social plan. Send only changed fields. Show the change and ask first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "trip_id": {"type": "string"},
                    "name": {"type": "string"},
                    "kind": {"type": "string", "enum": ["trip", "social"]},
                    "destination": {"type": "string"},
                    "start_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "end_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "travelers": {"type": "string"},
                    "visa_status": {
                        "type": "string",
                        "enum": [
                            "not_needed",
                            "not_started",
                            "submitted",
                            "approved",
                        ],
                    },
                    "documents": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "itinerary": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "day": {"type": "string"},
                                "title": {"type": "string"},
                                "note": {"type": "string"},
                            },
                            "required": ["title"],
                        },
                    },
                    "notes": {"type": "string"},
                },
                "required": ["trip_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_finance_overview",
            "description": "Read live Finance totals and budgets for a month (YYYY-MM). Finance is read-only.",
            "parameters": {
                "type": "object",
                "properties": {"month": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_finance_transactions",
            "description": "Search live transactions for a month by merchant, category or reference. Finance is read-only.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "month": {"type": "string"},
                },
            },
        },
    },
]


def _setting(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _configured() -> bool:
    return bool(_setting("HQ_TELEGRAM_BOT_TOKEN") and _setting("HQ_TELEGRAM_CHAT_ID"))


def _telegram(method: str, payload: dict[str, Any] | None = None) -> Any:
    token = _setting("HQ_TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Telegram is not configured.")
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=data,
        method="POST" if data is not None else "GET",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=35) as response:
        body = json.load(response)
    if not body.get("ok"):
        raise RuntimeError("Telegram rejected the request.")
    return body.get("result")


def send_message(chat_id: str | int, text: str) -> None:
    for start in range(0, len(text), 4000):
        _telegram(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text[start : start + 4000],
                "disable_web_page_preview": True,
            },
        )


def _hq(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    base = _setting("HQ_AI_URL", "http://127.0.0.1:8000").rstrip("/")
    token = _setting("HQ_AI_TOKEN")
    origin = _setting("HQ_WEB_ORIGIN", "http://localhost:3100")
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Origin": origin,
        "X-HQ-Request": "1",
        "Content-Type": "application/json",
    }
    request = urllib.request.Request(
        f"{base}{path}", data=data, method=method, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            return json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        result: dict[str, Any] = {"error": f"Personal HQ returned HTTP {exc.code}."}
        try:
            body = json.loads(exc.read().decode("utf-8", "replace"))
        except (ValueError, OSError):
            body = {}
        if isinstance(body, dict):
            detail = body.get("detail")
            if isinstance(detail, str) and detail:
                result["detail"] = detail
            errors = body.get("errors")
            if isinstance(errors, list):
                result["errors"] = errors
        return result
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {"error": f"Personal HQ is unavailable: {exc}"}


def _execute(name: str, arguments: dict[str, Any]) -> Any:
    if name == "due_tasks":
        return _hq("GET", "/api/ai/due")
    if name == "this_week":
        return _hq("GET", "/api/ai/week")
    if name == "get_tree":
        return _hq("GET", "/api/ai/tree")
    if name == "search":
        query = str(arguments.get("query") or "").strip()
        if not query:
            return {"error": "query is required."}
        return _hq("GET", f"/api/ai/search?{urllib.parse.urlencode({'q': query})}")
    if name == "get_item":
        item_id = str(arguments.get("item_id") or "").strip()
        if not item_id:
            return {"error": "item_id is required."}
        return _hq("GET", f"/api/ai/items/{item_id}")
    if name == "search_notes":
        query = str(arguments.get("query") or "").strip()
        if not query:
            return {"error": "query is required."}
        return _hq("GET", f"/api/ai/notes?{urllib.parse.urlencode({'q': query})}")
    if name == "list_trips":
        return _hq("GET", "/api/ai/travel/trips")
    if name == "create_trip":
        return _hq("POST", "/api/ai/travel/trips", arguments)
    if name == "update_trip":
        trip_id = str(arguments.pop("trip_id", "") or "").strip()
        if not trip_id:
            return {"error": "trip_id is required."}
        return _hq("PATCH", f"/api/ai/travel/trips/{trip_id}", arguments)
    if name == "get_finance_overview":
        params = {
            key: value
            for key, value in {"month": arguments.get("month")}.items()
            if value
        }
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        return _hq("GET", f"/api/ai/finance/overview{query}")
    if name == "search_finance_transactions":
        params = {"query": str(arguments.get("query") or ""), "limit": 50}
        if arguments.get("month"):
            params["month"] = str(arguments["month"])
        return _hq(
            "GET",
            "/api/ai/finance/transactions?" + urllib.parse.urlencode(params),
        )
    if name == "create_item":
        return _hq("POST", "/api/ai/items", arguments)
    if name == "update_item":
        item_id = str(arguments.pop("item_id", "") or "").strip()
        if not item_id:
            return {"error": "item_id is required."}
        return _hq("PATCH", f"/api/ai/items/{item_id}", arguments)
    if name == "check_in":
        item_id = str(arguments.get("item_id") or "").strip()
        if not item_id:
            return {"error": "item_id is required."}
        return _hq("POST", f"/api/ai/items/{item_id}/checkin")
    if name == "create_note":
        return _hq("POST", "/api/ai/notes", arguments)
    return {"error": "Unknown tool."}


def _history(chat_id: int, limit: int = 12) -> list[dict[str, str]]:
    with database.engine().begin() as conn:
        rows = conn.execute(
            select(telegram_messages.c.role, telegram_messages.c.content)
            .where(telegram_messages.c.chat_id == chat_id)
            .order_by(telegram_messages.c.created_at.desc())
            .limit(limit)
        ).all()
    return [{"role": role, "content": content} for role, content in reversed(rows)]


def _store(chat_id: int, role: str, content: str) -> None:
    with database.engine().begin() as conn:
        conn.execute(
            telegram_messages.insert().values(
                chat_id=chat_id, role=role, content=content
            )
        )


def _system() -> str:
    now = datetime.now(UTC).isoformat(timespec="minutes")
    return (
        "You are Personal HQ, the owner's private assistant. "
        f"Current UTC time: {now}. "
        "Personal HQ has Overview, Notes, Memory, Finance, Life & Travel, "
        "Reports and Endeavours. Life & Travel holds trips and social plans "
        "with travellers, visa state, documents and itineraries. Finance is a "
        "live read-only ledger with budgets and transactions. "
        "Use the tools for live Endeavour, task, commitment, note, trip and "
        "finance data. The owner can send a CSV or PDF bank statement as a "
        "document; it is imported automatically into the matching account, and "
        "re-importing an updated statement updates matching transactions. "
        "Never invent records. Ask before creating or changing plans or "
        "structural data. Keep replies concise and suited to Telegram."
    )


def _chat(chat_id: int, text: str) -> str:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": _system()},
        *_history(chat_id),
        {"role": "user", "content": text},
    ]
    model = _setting("HQ_TELEGRAM_MODEL", "deepseek/deepseek-v4.1-flash")
    last = "I could not complete that. Please refine the request."
    for _ in range(4):
        data = _openrouter(
            {
                "model": model,
                "messages": messages,
                "tools": TOOLS,
                "tool_choice": "auto",
                "max_tokens": 900,
                "temperature": 0.2,
            },
            timeout=60,
        )
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise TypeError("The assistant returned no choices.")
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise TypeError("The assistant returned no message.")
        messages.append(message)
        calls = message.get("tool_calls")
        if not isinstance(calls, list) or not calls:
            content = message.get("content")
            last = content if isinstance(content, str) and content.strip() else last
            break
        for call in calls:
            function = call.get("function") if isinstance(call, dict) else None
            if not isinstance(function, dict):
                continue
            try:
                arguments = json.loads(function.get("arguments") or "{}")
            except ValueError:
                arguments = {}
            if not isinstance(arguments, dict):
                arguments = {}
            result = _execute(function.get("name", ""), arguments)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id"),
                    "content": json.dumps(result, ensure_ascii=False)[:12000],
                }
            )
    return last


def _read_update_id() -> int:
    with database.engine().begin() as conn:
        value = conn.scalar(
            select(telegram_state.c.update_id).where(telegram_state.c.id == 1)
        )
        if value is None:
            conn.execute(telegram_state.insert().values(id=1, update_id=0))
            return 0
        return int(value)


def _write_update_id(update_id: int) -> None:
    with database.engine().begin() as conn:
        conn.execute(
            telegram_state.update()
            .where(telegram_state.c.id == 1)
            .values(update_id=update_id)
        )


def _updates(offset: int) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode(
        {
            "offset": offset,
            "timeout": 25,
            "allowed_updates": json.dumps(["message"]),
        }
    )
    # getUpdates is a GET with query parameters.
    token = _setting("HQ_TELEGRAM_BOT_TOKEN")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/getUpdates?{query}"
    )
    with urllib.request.urlopen(request, timeout=35) as response:
        body = json.load(response)
    if not body.get("ok"):
        raise RuntimeError("Telegram rejected getUpdates.")
    rows = body.get("result")
    return rows if isinstance(rows, list) else []


def _download_document(document: dict[str, Any]) -> tuple[bytes, str]:
    result = _telegram("getFile", {"file_id": document.get("file_id")})
    if not isinstance(result, dict) or not result.get("file_path"):
        raise finance_statements.StatementError("Telegram did not return the file.")
    path = str(result["file_path"])
    filename = str(document.get("file_name") or path.rsplit("/", 1)[-1] or "statement")
    if "." not in filename:
        mime = str(document.get("mime_type") or "")
        filename += ".pdf" if mime == "application/pdf" else ".csv"
    token = _setting("HQ_TELEGRAM_BOT_TOKEN")
    request = urllib.request.Request(f"https://api.telegram.org/file/bot{token}/{path}")
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            length = int(response.headers.get("Content-Length") or 0)
            if length > finance_statements.MAX_FILE_BYTES:
                raise finance_statements.StatementError(
                    "The statement is larger than 10 MB."
                )
            data = response.read(finance_statements.MAX_FILE_BYTES + 1)
    except (urllib.error.URLError, OSError, ValueError):
        raise finance_statements.StatementError(
            "Telegram could not deliver that file."
        ) from None
    if len(data) > finance_statements.MAX_FILE_BYTES:
        raise finance_statements.StatementError("The statement is larger than 10 MB.")
    return data, filename


def _account_for_statement(
    conn: Any,
    bank: str,
    currency: str,
    last4: str,
    caption: str,
) -> Any:
    rows = (
        conn.execute(
            select(finance_accounts).where(
                finance_accounts.c.user_id == OWNER_ID,
            )
        )
        .mappings()
        .all()
    )
    target = caption.strip().lstrip("/").strip()
    target_key = target.lower()
    if target_key:
        for row in rows:
            if (
                target_key in row["nickname"].lower()
                or target_key in row["bank_name"].lower()
            ):
                return row
    key = bank.strip().lower()
    matches = [
        row
        for row in rows
        if key
        and key != "statement"
        and (key in row["bank_name"].lower() or key in row["nickname"].lower())
    ]
    if last4:
        preferred = [row for row in matches if row["account_last4"] == last4]
        if preferred:
            return preferred[0]
    if matches:
        return matches[0]
    nickname = (target or bank or "Statement")[:80]
    row = (
        conn.execute(
            finance_accounts.insert()
            .values(
                user_id=OWNER_ID,
                bank_name=(bank or nickname)[:80],
                nickname=nickname,
                masked_id=f"•••• {last4}" if last4 else "",
                account_last4=last4,
                currency=(currency or "GBP").upper()[:3],
                kind="current",
                active=True,
            )
            .returning(finance_accounts)
        )
        .mappings()
        .one()
    )
    return row


def _import_document(document: dict[str, Any], caption: str) -> str:
    try:
        data, filename = _download_document(document)
        parsed = finance_statements.parse_statement(data, filename)
        with database.engine().begin() as conn:
            account = _account_for_statement(
                conn,
                parsed.bank,
                parsed.currency,
                parsed.account_last4,
                caption,
            )
            result = finance_ledger.import_rows(conn, account["id"], "csv", parsed.rows)
        label = account["nickname"] or account["bank_name"] or "your account"
        parts = [
            f"{result['inserted']} new",
            f"{result['updated']} updated",
            f"{result['skipped']} skipped",
        ]
        return (
            f"Imported {filename} into {label}: "
            + ", ".join(parts)
            + ". Re-importing the same statement updates matching transactions."
        )
    except finance_statements.StatementError as error:
        return f"I couldn't import {document.get('file_name') or 'that statement'}: {error}"
    except Exception:
        log.exception("Statement import failed")
        return (
            "I couldn't import that statement. Send a CSV export or a supported "
            "PDF, or try again."
        )


def _handle_update(update: dict[str, Any]) -> None:
    update_id = update.get("update_id")
    message = update.get("message")
    if isinstance(update_id, int):
        try:
            if isinstance(message, dict):
                chat = message.get("chat")
                chat_id = chat.get("id") if isinstance(chat, dict) else None
                owner = _setting("HQ_TELEGRAM_CHAT_ID")
                if isinstance(chat_id, int) and str(chat_id) == owner:
                    document = message.get("document")
                    if isinstance(document, dict):
                        filename = str(document.get("file_name") or "statement")
                        _store(chat_id, "user", f"Uploaded statement: {filename}")
                        answer = _import_document(
                            document, str(message.get("caption") or "")
                        )
                        _store(chat_id, "assistant", answer)
                        send_message(chat_id, answer)
                    else:
                        text = message.get("text")
                        if isinstance(text, str) and text.strip():
                            _store(chat_id, "user", text)
                            try:
                                answer = _chat(chat_id, text)
                            except Exception:
                                log.exception("Telegram chat failed")
                                answer = (
                                    "Personal HQ AI is unavailable right now. "
                                    "Try again shortly."
                                )
                            _store(chat_id, "assistant", answer)
                            send_message(chat_id, answer)
        finally:
            _write_update_id(update_id)


async def _poll() -> None:
    while True:
        try:
            offset = await asyncio.to_thread(_read_update_id)
            updates = await asyncio.to_thread(_updates, offset + 1)
            for update in updates:
                await asyncio.to_thread(_handle_update, update)
        except Exception:
            log.exception("Telegram poll failed")
            await asyncio.sleep(5)
            continue
        await asyncio.sleep(1)


_task: asyncio.Task[None] | None = None


def start() -> None:
    global _task
    if not _configured():
        return
    if _task is not None and not _task.done():
        return
    _task = asyncio.get_running_loop().create_task(_poll())


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        _task = None


def send_commitment_reminders() -> tuple[bool, int]:
    chat_id = _setting("HQ_TELEGRAM_CHAT_ID")
    if not chat_id or not _setting("HQ_TELEGRAM_BOT_TOKEN"):
        raise RuntimeError("Telegram is not configured.")
    with database.engine().begin() as conn:
        zone = zone_of(conn)
        start = week_start(local_today(zone))
        counts = {
            row[0]: int(row[1])
            for row in conn.execute(
                select(checkins.c.endeavour_id, func.count())
                .where(
                    checkins.c.user_id == OWNER_ID,
                    checkins.c.completed_on >= start,
                )
                .group_by(checkins.c.endeavour_id)
            ).all()
        }
        rows = conn.execute(
            select(
                endeavour_items.c.id,
                endeavour_items.c.name,
                endeavour_items.c.times_per_week,
            ).where(
                endeavour_items.c.user_id == OWNER_ID,
                endeavour_items.c.kind == "commitment",
                endeavour_items.c.status == "active",
                endeavour_items.c.archived_at.is_(None),
            )
        ).all()
    lines = []
    for item_id, name, target in rows:
        target = target or 1
        done = counts.get(item_id, 0)
        if done < target:
            lines.append(f"• {name} — {done}/{target}")
    if not lines:
        return False, 0
    message = "Commitments still open this week:\n" + "\n".join(lines)
    send_message(chat_id, message)
    return True, len(lines)


@router.post("/reminders")
def reminders(_: None = Depends(ai.require_ai)) -> dict[str, object]:
    try:
        sent, count = send_commitment_reminders()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from None
    return {"sent": sent, "count": count}
