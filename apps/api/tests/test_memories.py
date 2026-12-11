import json
import secrets
import urllib.error
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from email.message import Message
from typing import Any, Self
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from app import database, owner
from app.main import app

path = "/api/memories"
write = {
    "Origin": "http://localhost:3000",
    "X-HQ-Request": "1",
    "Content-Type": "application/json",
}
memory_id = "0f8fad5b-d9cb-469f-a165-70867728950e"


class Upstream:
    def __init__(self, payload: object) -> None:
        self.payload = payload

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()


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


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, TestClient]]:
    db, token = build()
    monkeypatch.setenv("HQ_WEB_PORT", "3000")
    monkeypatch.setenv("OPEN_WEBUI_URL", "http://open-webui:8080")
    monkeypatch.setenv("OPEN_WEBUI_API_KEY", "test-key")
    with patch.object(database, "engine", return_value=db):
        yield client(db, token), client(db)


def test_memories_require_the_owner_session(
    world: tuple[TestClient, TestClient],
) -> None:
    owner_client, anonymous = world
    assert anonymous.get(path).status_code == 401
    with patch("app.memories.urllib.request.urlopen", return_value=Upstream([])):
        assert owner_client.get(path).status_code == 200


def test_list_forwards_to_openwebui(world: tuple[TestClient, TestClient]) -> None:
    owner_client, _ = world
    rows: list[dict[str, Any]] = [
        {
            "id": memory_id,
            "content": "Likes tea",
            "type": "user",
            "path": None,
            "meta": {},
        }
    ]
    with patch(
        "app.memories.urllib.request.urlopen", return_value=Upstream(rows)
    ) as upstream:
        body = owner_client.get(path).json()
    assert body[0]["content"] == "Likes tea"
    request = upstream.call_args.args[0]
    assert request.full_url == "http://open-webui:8080/api/v1/memories/"
    assert request.get_header("Authorization") == "Bearer test-key"


def test_add_validates_and_forwards(world: tuple[TestClient, TestClient]) -> None:
    owner_client, _ = world
    created: dict[str, Any] = {
        "id": memory_id,
        "content": "New",
        "type": "context",
        "path": None,
        "meta": {},
    }
    with patch(
        "app.memories.urllib.request.urlopen", return_value=Upstream(created)
    ) as upstream:
        response = owner_client.post(path, headers=write, json={"content": "New"})
    assert response.status_code == 201
    request = upstream.call_args.args[0]
    assert request.full_url.endswith("/api/v1/memories/add")
    assert json.loads(request.data) == {
        "content": "New",
        "type": "context",
        "path": None,
    }
    assert (
        owner_client.post(path, headers=write, json={"content": ""}).status_code == 422
    )
    assert (
        owner_client.post(path, headers=write, json={"content": "x" * 2001}).status_code
        == 422
    )


def test_update_requires_a_field_and_delete_returns_deleted(
    world: tuple[TestClient, TestClient],
) -> None:
    owner_client, _ = world
    updated: dict[str, Any] = {
        "id": memory_id,
        "content": "Changed",
        "type": "user",
        "path": None,
        "meta": {},
    }
    with patch(
        "app.memories.urllib.request.urlopen", return_value=Upstream(updated)
    ) as upstream:
        response = owner_client.patch(
            f"{path}/{memory_id}", headers=write, json={"content": "Changed"}
        )
        deleted = owner_client.delete(f"{path}/{memory_id}", headers=write)
    assert response.status_code == 200
    assert deleted.json() == {"deleted": True}
    urls = [call.args[0].full_url for call in upstream.call_args_list]
    assert urls[0].endswith(f"/api/v1/memories/{memory_id}/update")
    assert urls[1].endswith(f"/api/v1/memories/{memory_id}")
    assert (
        owner_client.patch(f"{path}/{memory_id}", headers=write, json={}).status_code
        == 422
    )


def test_upstream_errors_become_404_502_or_503(
    world: tuple[TestClient, TestClient],
) -> None:
    owner_client, _ = world
    missing = urllib.error.HTTPError("u", 404, "missing", Message(), None)
    with patch("app.memories.urllib.request.urlopen", side_effect=missing):
        assert (
            owner_client.delete(f"{path}/{memory_id}", headers=write).status_code == 404
        )
    with patch(
        "app.memories.urllib.request.urlopen",
        side_effect=urllib.error.HTTPError("u", 500, "bad", Message(), None),
    ):
        assert owner_client.get(path).status_code == 502
    with patch(
        "app.memories.urllib.request.urlopen",
        side_effect=urllib.error.URLError("down"),
    ):
        assert owner_client.get(path).status_code == 503
