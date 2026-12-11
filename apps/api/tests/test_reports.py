import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Self, cast
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, select
from sqlalchemy.pool import StaticPool

from app import database, main, owner
from app.main import app
from app.reports import automation_failures, reports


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


def test_report_tables_have_defaults() -> None:
    db, _ = build()
    assert {"reports", "automation_failures"} <= set(owner.metadata.tables)
    with db.begin() as conn:
        conn.execute(
            reports.insert().values(
                user_id=1,
                kind="daily",
                title="Today",
                body="# Today",
            )
        )
        row = conn.execute(select(reports)).mappings().one()
        assert row["sources"] == []
        assert row["summary"] == ""
        assert int(row["cost_usd"]) == 0
        assert row["prompt_tokens"] == 0
        conn.execute(
            automation_failures.insert().values(
                user_id=1, workflow="daily", message="boom"
            )
        )
        failure = conn.execute(select(automation_failures)).mappings().one()
        assert failure["resolved_at"] is None


def test_readiness_requires_report_tables() -> None:
    class FakeConnection:
        def __init__(self) -> None:
            self.statements: list[str] = []

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def scalar(self, statement: object) -> bool:
            self.statements.append(str(statement))
            return True

    class FakeEngine:
        def __init__(self) -> None:
            self.connection = FakeConnection()

        def connect(self) -> FakeConnection:
            return self.connection

    fake = FakeEngine()
    with patch.object(main, "engine", return_value=fake):
        assert main.probe() is True
    for table in ("reports", "automation_failures"):
        assert table in fake.connection.statements[0]


from datetime import time
from zoneinfo import ZoneInfo

from app.endeavours import checkins, endeavour_items, ensure_general
from app.reports import daily_report, weekly_report


def seed_item(conn: Connection, container_id: UUID, name: str, **fields: Any) -> UUID:
    values = {
        "user_id": 1,
        "endeavour_id": container_id,
        "kind": "task",
        "name": name,
        "status": "active",
    }
    values.update(fields)
    conn.execute(endeavour_items.insert().values(**values))
    return cast(
        UUID,
        conn.execute(
            select(endeavour_items.c.id).where(endeavour_items.c.name == name)
        ).scalar_one(),
    )


def test_daily_report_contains_due_commitments_and_completed() -> None:
    db, _ = build()
    zone = ZoneInfo("UTC")
    today = datetime.now(UTC).date()
    with db.begin() as conn:
        general = ensure_general(conn)
        seed_item(
            conn,
            general["id"],
            "Due task",
            due_at=datetime.combine(today, time(12), UTC),
        )
        seed_item(
            conn,
            general["id"],
            "Done task",
            status="done",
            completed_at=datetime.now(UTC) - timedelta(hours=1),
        )
        commitment_id = seed_item(
            conn,
            general["id"],
            "Daily walk",
            kind="commitment",
            times_per_week=1,
        )
        conn.execute(
            checkins.insert().values(
                user_id=1, endeavour_id=commitment_id, completed_on=today
            )
        )
        report = daily_report(conn, zone)
    body = report["body"]
    assert "## Due and overdue" in body
    assert "Due task" in body
    assert "Done task" in body
    assert "1/1" in body
    assert report["period_start"] == today
    assert report["period_end"] == today


def test_weekly_report_contains_stalled_and_open_items() -> None:
    db, _ = build()
    zone = ZoneInfo("UTC")
    today = datetime.now(UTC).date()
    with db.begin() as conn:
        general = ensure_general(conn)
        seed_item(
            conn,
            general["id"],
            "Stalled project",
            kind="project",
            updated_at=datetime.now(UTC) - timedelta(days=20),
        )
        seed_item(
            conn,
            general["id"],
            "Open task",
            due_at=datetime.combine(today + timedelta(days=1), time(12), UTC),
        )
        seed_item(
            conn,
            general["id"],
            "Weekly done",
            status="done",
            completed_at=datetime.now(UTC) - timedelta(days=2),
        )
        report = weekly_report(conn, zone)
    body = report["body"]
    assert "## Stalled items" in body
    assert "Stalled project" in body
    assert "Open task" in body
    assert "Weekly done" in body


def test_empty_reports_still_have_readable_sections() -> None:
    db, _ = build()
    zone = ZoneInfo("UTC")
    with db.begin() as conn:
        daily = daily_report(conn, zone)
        weekly = weekly_report(conn, zone)
    assert "Nothing due." in daily["body"]
    assert "No commitments." in daily["body"]
    assert "Nothing completed." in daily["body"]
    assert "Nothing stalled." in weekly["body"]
    assert "No dated tasks." in weekly["body"]


from app.reports import summarize


def test_summary_is_empty_without_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert summarize("body") == ("", 0.0, 0, 0)


write = {
    "Origin": "http://localhost:3000",
    "X-HQ-Request": "1",
    "Content-Type": "application/json",
}
ai_headers = {
    **write,
    "Authorization": "Bearer test-ai-token",
}


def test_owner_report_routes_and_automation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    monkeypatch.setenv("HQ_AI_TOKEN", "test-ai-token")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        owner = client(db, token)
        assert owner.get("/api/reports").status_code == 200
        assert client(db).get("/api/reports").status_code == 401

        daily = owner.post("/api/reports/daily", headers=write)
        assert daily.status_code == 201, daily.text
        assert daily.json()["kind"] == "daily"
        weekly = owner.post("/api/reports/weekly", headers=write)
        assert weekly.status_code == 201
        again = owner.post("/api/reports/daily", headers=write)
        assert again.status_code == 201
        assert again.json()["id"] == daily.json()["id"]
        report_id = daily.json()["id"]
        assert owner.get(f"/api/reports/{report_id}").status_code == 200
        assert len(owner.get("/api/reports").json()) == 2

        assert (
            owner.post("/api/automation/daily", headers=ai_headers, json={}).status_code
            == 201
        )
        assert (
            owner.post("/api/automation/daily", headers=write, json={}).status_code
            == 401
        )
        failure = owner.post(
            "/api/automation/failures",
            headers=ai_headers,
            json={"workflow": "daily", "message": "boom"},
        )
        assert failure.status_code == 201
        failures = owner.get("/api/reports/failures").json()
        assert failures[0]["workflow"] == "daily"
        resolved = owner.post(
            f"/api/reports/failures/{failures[0]['id']}/resolve",
            headers=write,
            json={},
        )
        assert resolved.json() == {"resolved": True}
