import secrets
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from app import database, owner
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
