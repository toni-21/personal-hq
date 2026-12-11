"""Daily and weekly reports plus automation failures."""

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, TypedDict
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    Connection,
    Date,
    DateTime,
    Engine,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    RowMapping,
    String,
    Table,
    Text,
    Uuid,
    func,
    select,
)

from app import ai, auth, database
from app.endeavours import (
    checkins,
    endeavour_items,
    endeavours,
    local_today,
    week_start,
    zone_of,
)
from app.owner import OWNER_ID, metadata

stamp = DateTime(timezone=True)


class ReportDraft(TypedDict):
    title: str
    body: str
    period_start: date
    period_end: date


reports = Table(
    "reports",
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
    Column("title", String(200), nullable=False),
    Column("body", Text, nullable=False, default=""),
    Column("summary", Text, nullable=False, default=""),
    Column("sources", JSON, nullable=False, default=list),
    Column("period_start", Date),
    Column("period_end", Date),
    Column("cost_usd", Numeric(12, 6), nullable=False, default=0),
    Column("prompt_tokens", Integer, nullable=False, default=0),
    Column("completion_tokens", Integer, nullable=False, default=0),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    CheckConstraint(
        "kind IN ('daily','weekly')",
        name="reports_kind_check",
    ),
)
Index("reports_user_created_idx", reports.c.user_id, reports.c.created_at.desc())
Index(
    "reports_period_key",
    reports.c.user_id,
    reports.c.kind,
    reports.c.period_start,
    unique=True,
    postgresql_where=reports.c.period_start.is_not(None),
)

automation_failures = Table(
    "automation_failures",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("workflow", String(80), nullable=False),
    Column("message", Text, nullable=False),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("resolved_at", stamp),
)
Index(
    "automation_failures_user_created_idx",
    automation_failures.c.user_id,
    automation_failures.c.created_at.desc(),
)


def _day(value: datetime, zone: ZoneInfo) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(zone).date().isoformat()


def _bullet(lines: list[str], empty: str) -> str:
    return "\n".join(f"- {line}" for line in lines) if lines else empty


def _commitment_counts(conn: Connection, start: date, end: date) -> dict[UUID, int]:
    rows = conn.execute(
        select(checkins.c.endeavour_id, func.count())
        .where(
            checkins.c.user_id == OWNER_ID,
            checkins.c.completed_on >= start,
            checkins.c.completed_on <= end,
        )
        .group_by(checkins.c.endeavour_id)
    ).all()
    return {row[0]: int(row[1]) for row in rows}


def _commitment_lines(conn: Connection, start: date, end: date) -> list[str]:
    counts = _commitment_counts(conn, start, end)
    rows = conn.execute(
        select(
            endeavour_items.c.id,
            endeavour_items.c.name,
            endeavour_items.c.times_per_week,
        ).where(
            endeavour_items.c.user_id == OWNER_ID,
            endeavour_items.c.kind == "commitment",
            endeavour_items.c.archived_at.is_(None),
        )
    ).all()
    lines = []
    for item_id, name, target in rows:
        target = target or 1
        lines.append(f"**{name}** — {counts.get(item_id, 0)}/{target}")
    return lines


def daily_report(conn: Connection, zone: ZoneInfo) -> ReportDraft:
    today = local_today(zone)
    tomorrow = datetime.combine(
        today + timedelta(days=1), time.min, tzinfo=zone
    ).astimezone(UTC)
    due = conn.execute(
        select(
            endeavour_items.c.name,
            endeavour_items.c.due_at,
            endeavours.c.name.label("container"),
        )
        .join(endeavours, endeavours.c.id == endeavour_items.c.endeavour_id)
        .where(
            endeavour_items.c.user_id == OWNER_ID,
            endeavour_items.c.kind == "task",
            endeavour_items.c.status != "done",
            endeavour_items.c.archived_at.is_(None),
            endeavour_items.c.due_at.is_not(None),
            endeavour_items.c.due_at < tomorrow,
        )
        .order_by(endeavour_items.c.due_at)
    ).all()
    completed = conn.execute(
        select(
            endeavour_items.c.name,
            endeavour_items.c.completed_at,
            endeavours.c.name.label("container"),
        )
        .join(endeavours, endeavours.c.id == endeavour_items.c.endeavour_id)
        .where(
            endeavour_items.c.user_id == OWNER_ID,
            endeavour_items.c.kind == "task",
            endeavour_items.c.status == "done",
            endeavour_items.c.completed_at.is_not(None),
            endeavour_items.c.completed_at >= datetime.now(UTC) - timedelta(days=1),
        )
        .order_by(endeavour_items.c.completed_at.desc())
    ).all()
    due_lines = [
        f"**{name}** — {container} (due {_day(due_at, zone)})"
        for name, due_at, container in due
    ]
    completed_lines = [
        f"**{name}** — {container} ({_day(done, zone)})"
        for name, done, container in completed
    ]
    start = week_start(today)
    commitment_lines = _commitment_lines(conn, start, start + timedelta(days=6))
    body = "\n\n".join(
        [
            f"# Daily briefing — {today.isoformat()}",
            "## Due and overdue\n" + _bullet(due_lines, "Nothing due."),
            "## This week's commitments\n"
            + _bullet(commitment_lines, "No commitments."),
            "## Completed in the last day\n"
            + _bullet(completed_lines, "Nothing completed."),
        ]
    )
    return {
        "title": f"Daily briefing — {today.isoformat()}",
        "body": body,
        "period_start": today,
        "period_end": today,
    }


def weekly_report(conn: Connection, zone: ZoneInfo) -> ReportDraft:
    today = local_today(zone)
    start = today - timedelta(days=6)
    since = datetime.combine(start, time.min, tzinfo=zone).astimezone(UTC)
    completed = conn.execute(
        select(
            endeavour_items.c.name,
            endeavour_items.c.completed_at,
            endeavours.c.name.label("container"),
        )
        .join(endeavours, endeavours.c.id == endeavour_items.c.endeavour_id)
        .where(
            endeavour_items.c.user_id == OWNER_ID,
            endeavour_items.c.kind == "task",
            endeavour_items.c.status == "done",
            endeavour_items.c.completed_at.is_not(None),
            endeavour_items.c.completed_at >= since,
        )
        .order_by(endeavour_items.c.completed_at.desc())
    ).all()
    stalled = conn.execute(
        select(
            endeavour_items.c.name,
            endeavour_items.c.kind,
            endeavour_items.c.updated_at,
            endeavours.c.name.label("container"),
        )
        .join(endeavours, endeavours.c.id == endeavour_items.c.endeavour_id)
        .where(
            endeavour_items.c.user_id == OWNER_ID,
            endeavour_items.c.kind.in_(("goal", "project", "task")),
            endeavour_items.c.status == "active",
            endeavour_items.c.archived_at.is_(None),
            endeavour_items.c.updated_at < datetime.now(UTC) - timedelta(days=14),
        )
        .order_by(endeavour_items.c.updated_at)
        .limit(10)
    ).all()
    open_tasks = conn.execute(
        select(
            endeavour_items.c.name,
            endeavour_items.c.due_at,
            endeavours.c.name.label("container"),
        )
        .join(endeavours, endeavours.c.id == endeavour_items.c.endeavour_id)
        .where(
            endeavour_items.c.user_id == OWNER_ID,
            endeavour_items.c.kind == "task",
            endeavour_items.c.status != "done",
            endeavour_items.c.archived_at.is_(None),
            endeavour_items.c.due_at.is_not(None),
        )
        .order_by(endeavour_items.c.due_at)
        .limit(10)
    ).all()
    week = week_start(today)
    commitment_lines = _commitment_lines(conn, week, week + timedelta(days=6))
    completed_lines = [
        f"**{name}** — {container} ({_day(done, zone)})"
        for name, done, container in completed
    ]
    stalled_lines = [
        f"**{name}** — {container} ({kind} untouched since {_day(updated, zone)})"
        for name, kind, updated, container in stalled
    ]
    open_lines = [
        f"**{name}** — {container} (due {_day(due_at, zone)})"
        for name, due_at, container in open_tasks
    ]
    body = "\n\n".join(
        [
            f"# Weekly review — {start.isoformat()} to {today.isoformat()}",
            "## Completed this week\n" + _bullet(completed_lines, "Nothing completed."),
            "## Commitment check-ins\n" + _bullet(commitment_lines, "No commitments."),
            "## Stalled items\n" + _bullet(stalled_lines, "Nothing stalled."),
            "## Open tasks\n" + _bullet(open_lines, "No dated tasks."),
        ]
    )
    return {
        "title": f"Weekly review — {start.isoformat()} to {today.isoformat()}",
        "body": body,
        "period_start": start,
        "period_end": today,
    }


def _openrouter(payload: dict[str, Any], timeout: int = 120) -> dict[str, Any]:
    key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY is not set.")
    request = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    if not isinstance(data, dict):
        raise TypeError("OpenRouter returned an unexpected response.")
    return data


def _usage(data: dict[str, Any]) -> tuple[float, int, int]:
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return 0.0, 0, 0
    return (
        float(usage.get("cost") or 0),
        int(usage.get("prompt_tokens") or 0),
        int(usage.get("completion_tokens") or 0),
    )


def _message(data: dict[str, Any]) -> dict[str, Any]:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("OpenRouter returned no choices.")
    first = choices[0]
    if not isinstance(first, dict):
        raise TypeError("OpenRouter returned an unexpected choice.")
    message = first.get("message")
    if not isinstance(message, dict):
        raise TypeError("OpenRouter returned no message.")
    return message


def summarize(body: str) -> tuple[str, float, int, int]:
    model = os.getenv("HQ_REPORT_MODEL", "deepseek/deepseek-v4.1-flash").strip()
    if not model or not os.getenv("OPENROUTER_API_KEY", "").strip():
        return "", 0.0, 0, 0
    try:
        data = _openrouter(
            {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Summarize this Personal HQ report in two short "
                            "paragraphs. Be factual and do not invent items."
                        ),
                    },
                    {"role": "user", "content": body},
                ],
                "max_tokens": 500,
                "temperature": 0.2,
            },
            timeout=10,
        )
        message = _message(data)
        summary = message.get("content")
        cost, prompt, completion = _usage(data)
        return (
            summary if isinstance(summary, str) else "",
            cost,
            prompt,
            completion,
        )
    except (urllib.error.URLError, OSError, TypeError, ValueError, RuntimeError):
        return "", 0.0, 0, 0


class FailureCreate(BaseModel):
    workflow: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=2000)


def _report_view(row: RowMapping) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "kind": row["kind"],
        "title": row["title"],
        "body": row["body"],
        "summary": row["summary"],
        "sources": row["sources"] or [],
        "period_start": (
            row["period_start"].isoformat() if row["period_start"] else None
        ),
        "period_end": row["period_end"].isoformat() if row["period_end"] else None,
        "cost_usd": float(row["cost_usd"] or 0),
        "prompt_tokens": int(row["prompt_tokens"] or 0),
        "completion_tokens": int(row["completion_tokens"] or 0),
        "created_at": auth.utc(row["created_at"]).isoformat(),
    }


def _failure_view(row: RowMapping) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "workflow": row["workflow"],
        "message": row["message"],
        "created_at": auth.utc(row["created_at"]).isoformat(),
        "resolved": row["resolved_at"] is not None,
    }


def _owner(request: Request) -> None:
    with database.engine().begin() as conn:
        auth.require(request, conn)


def _generate(engine_factory: Callable[[], Engine], kind: str) -> dict[str, Any]:
    with engine_factory().begin() as conn:
        zone = zone_of(conn)
        draft = (
            daily_report(conn, zone) if kind == "daily" else weekly_report(conn, zone)
        )
        existing = conn.execute(
            select(reports.c.id).where(
                reports.c.user_id == OWNER_ID,
                reports.c.kind == kind,
                reports.c.period_start == draft["period_start"],
            )
        ).scalar_one_or_none()
        if existing:
            row = (
                conn.execute(
                    reports.update()
                    .where(reports.c.id == existing)
                    .values(
                        title=draft["title"],
                        body=draft["body"],
                        period_end=draft["period_end"],
                        created_at=datetime.now(UTC),
                    )
                    .returning(reports)
                )
                .mappings()
                .one()
            )
            return _report_view(row)
        row = (
            conn.execute(
                reports.insert()
                .values(
                    user_id=OWNER_ID,
                    kind=kind,
                    title=draft["title"],
                    body=draft["body"],
                    summary="",
                    sources=[],
                    period_start=draft["period_start"],
                    period_end=draft["period_end"],
                    cost_usd=0,
                    prompt_tokens=0,
                    completion_tokens=0,
                )
                .returning(reports)
            )
            .mappings()
            .one()
        )
        report_id = row["id"]
        body = draft["body"]
    summary, cost, prompt, completion = summarize(body)
    if summary:
        with engine_factory().begin() as conn:
            row = (
                conn.execute(
                    reports.update()
                    .where(reports.c.id == report_id)
                    .values(
                        summary=summary,
                        cost_usd=cost,
                        prompt_tokens=prompt,
                        completion_tokens=completion,
                    )
                    .returning(reports)
                )
                .mappings()
                .one()
            )
            return _report_view(row)
    return _report_view(row)


reports_router = APIRouter(prefix="/api/reports")
automation_router = APIRouter(prefix="/api/automation")


@reports_router.get("")
def list_reports(request: Request) -> list[dict[str, Any]]:
    _owner(request)
    with database.engine().begin() as conn:
        rows = (
            conn.execute(
                select(reports)
                .where(reports.c.user_id == OWNER_ID)
                .order_by(reports.c.created_at.desc())
                .limit(100)
            )
            .mappings()
            .all()
        )
        return [_report_view(row) for row in rows]


@reports_router.get("/failures")
def list_failures(request: Request) -> list[dict[str, Any]]:
    _owner(request)
    with database.engine().begin() as conn:
        rows = (
            conn.execute(
                select(automation_failures)
                .where(automation_failures.c.user_id == OWNER_ID)
                .order_by(automation_failures.c.created_at.desc())
                .limit(100)
            )
            .mappings()
            .all()
        )
        return [_failure_view(row) for row in rows]


@reports_router.post("/failures/{failure_id}/resolve")
def resolve_failure(failure_id: UUID, request: Request) -> dict[str, bool]:
    _owner(request)
    with database.engine().begin() as conn:
        changed = (
            conn.execute(
                automation_failures.update()
                .where(
                    automation_failures.c.id == failure_id,
                    automation_failures.c.user_id == OWNER_ID,
                    automation_failures.c.resolved_at.is_(None),
                )
                .values(resolved_at=datetime.now(UTC))
            ).rowcount
            or 0
        )
    if not changed:
        raise HTTPException(404, "Failure not found.")
    return {"resolved": True}


@reports_router.get("/{report_id}")
def read_report(report_id: UUID, request: Request) -> dict[str, Any]:
    _owner(request)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                select(reports).where(
                    reports.c.id == report_id, reports.c.user_id == OWNER_ID
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise HTTPException(404, "Report not found.")
        return _report_view(row)


@reports_router.post("/daily", status_code=201)
def create_daily(request: Request) -> dict[str, Any]:
    _owner(request)
    return _generate(database.engine, "daily")


@reports_router.post("/weekly", status_code=201)
def create_weekly(request: Request) -> dict[str, Any]:
    _owner(request)
    return _generate(database.engine, "weekly")


@automation_router.post("/daily", status_code=201)
def automation_daily(_: None = Depends(ai.require_ai)) -> dict[str, Any]:
    return _generate(database.engine, "daily")


@automation_router.post("/weekly", status_code=201)
def automation_weekly(_: None = Depends(ai.require_ai)) -> dict[str, Any]:
    return _generate(database.engine, "weekly")


@automation_router.post("/failures", status_code=201)
def automation_failure(
    data: FailureCreate, _: None = Depends(ai.require_ai)
) -> dict[str, str]:
    with database.engine().begin() as conn:
        failure_id = conn.execute(
            automation_failures.insert()
            .values(user_id=OWNER_ID, workflow=data.workflow, message=data.message)
            .returning(automation_failures.c.id)
        ).scalar_one()
    return {"id": str(failure_id)}
