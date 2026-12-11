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


def test_travel_crud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        owner_client = client(db, token)
        assert client(db).get("/api/travel/trips").status_code == 401
        trip = owner_client.post(
            "/api/travel/trips",
            headers=write,
            json={
                "name": "Japan",
                "destination": "Tokyo",
                "start_date": "2027-04-01",
                "end_date": "2027-04-14",
                "status": "planned",
                "notes": "Cherry blossom",
            },
        )
        assert trip.status_code == 201, trip.text
        trip_id = trip.json()["id"]
        updated = owner_client.patch(
            f"/api/travel/trips/{trip_id}",
            headers=write,
            json={"status": "active"},
        )
        assert updated.json()["status"] == "active"
        assert owner_client.get("/api/travel/trips").json()[0]["name"] == "Japan"
        assert owner_client.delete(
            f"/api/travel/trips/{trip_id}", headers=write
        ).json() == {"deleted": True}
        assert owner_client.get("/api/travel/trips").json() == []
