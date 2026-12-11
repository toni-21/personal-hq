import json
import secrets
import urllib.error
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Self
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.pool import StaticPool

from app import ai, database, main, note_store, owner
from app.ai import ai_audit, ai_focus
from app.endeavours import endeavour_items as items_table
from app.endeavours import endeavours as endeavours_table
from app.main import app

AI_TOKEN = secrets.token_urlsafe(24)
ENV = {"HQ_WEB_PORT": "3000", "HQ_AI_TOKEN": AI_TOKEN}
ai_headers = {
    "Origin": "http://localhost:3000",
    "X-HQ-Request": "1",
    "Authorization": f"Bearer {AI_TOKEN}",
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


def owner_client(token: str) -> TestClient:
    c = TestClient(app, base_url="http://localhost")
    c.cookies.set("hq_session", token)
    return c


def make_container(c: TestClient, **fields: object) -> Any:
    response = c.post("/api/ai/endeavours", headers=ai_headers, json=fields)
    assert response.status_code == 201, response.text
    return response.json()


def make_item(c: TestClient, container: dict[str, Any], **fields: object) -> Any:
    response = c.post(
        "/api/ai/items",
        headers=ai_headers,
        json=dict(fields, endeavour_id=container["id"]),
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_foreign(db: Engine) -> tuple[UUID, UUID]:
    container, item = uuid4(), uuid4()
    with db.begin() as conn:
        conn.execute(
            endeavours_table.insert().values(
                id=container,
                user_id=2,
                name="Foreign",
                sort_order=0,
                is_general=False,
            )
        )
        conn.execute(
            items_table.insert().values(
                id=item,
                user_id=2,
                endeavour_id=container,
                kind="task",
                name="Elsewhere",
                sort_order=0,
            )
        )
    return container, item


def audit_rows(db: Engine) -> list[Any]:
    with db.begin() as conn:
        return list(
            conn.execute(select(ai_audit).order_by(ai_audit.c.created_at)).all()
        )


@pytest.fixture
def world(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Engine, str, TestClient, Path]]:
    db, token = build()
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("HQ_AI_TOKEN", AI_TOKEN)
    monkeypatch.setenv("HQ_NOTES_DIR", str(vault))
    with patch.object(database, "engine", return_value=db):
        yield db, token, TestClient(app, base_url="http://localhost"), vault


@pytest.fixture(autouse=True)
def clear_usage_cache() -> Iterator[None]:
    ai._usage_cache = None
    ai._usage_cached_at = None
    yield


@patch.dict("os.environ", ENV)
def test_token_and_guards() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = TestClient(app, base_url="http://localhost")
        for headers in (
            {},
            {"Authorization": "Bearer wrong"},
            {"Authorization": f"Token {AI_TOKEN}"},
            {"Authorization": f"Bearer {AI_TOKEN}x"},
        ):
            assert c.get("/api/ai/tree", headers=headers).status_code == 401
        assert c.get("/api/ai/tree", headers=ai_headers).status_code == 200
        assert (
            c.get(
                "/api/ai/tree", headers=ai_headers, cookies={"hq_session": token}
            ).status_code
            == 200
        )
        # An owner session alone cannot use the scoped AI routes.
        assert (
            owner_client(token)
            .get("/api/ai/tree", headers={"Origin": "http://localhost:3000"})
            .status_code
            == 401
        )
        with patch.dict("os.environ", {"HQ_AI_TOKEN": ""}):
            assert c.get("/api/ai/tree", headers=ai_headers).status_code == 401
        # The existing trusted-origin and JSON guard still applies.
        body = {"name": "Guarded"}
        for broken in (
            {k: v for k, v in ai_headers.items() if k != "Origin"},
            {k: v for k, v in ai_headers.items() if k != "X-HQ-Request"},
            dict(ai_headers, Origin="https://evil.invalid"),
        ):
            assert (
                c.post("/api/ai/endeavours", headers=broken, json=body).status_code
                == 403
            )
        assert (
            c.post(
                "/api/ai/endeavours",
                headers={**ai_headers, "Content-Type": "text/plain"},
                content="{}",
            ).status_code
            == 403
        )


@patch.dict("os.environ", ENV)
def test_focus_owner_and_ai() -> None:
    db, token = build()
    foreign_container, foreign_item = add_foreign(db)
    with patch.object(database, "engine", return_value=db):
        ai = TestClient(app, base_url="http://localhost")
        owner_api = owner_client(token)
        life = make_container(ai, name="Life")
        goal = make_item(ai, life, kind="goal", name="Goal")
        task = make_item(ai, life, kind="task", name="Task", parent_item_id=goal["id"])

        assert ai.get("/api/ai/focus", headers=ai_headers).json() is None
        assert (
            owner_api.get(
                "/api/ai/focus", headers={"Origin": "http://localhost:3000"}
            ).status_code
            == 401
        )
        set_item = owner_api.post(
            "/api/ai/focus",
            headers={
                "Origin": "http://localhost:3000",
                "X-HQ-Request": "1",
            },
            json={"node_type": "item", "node_id": task["id"]},
        )
        assert set_item.status_code == 200, set_item.text
        focused = set_item.json()
        assert focused["node_type"] == "item" and focused["name"] == "Task"
        assert focused["item"]["id"] == task["id"]
        assert focused["container"]["id"] == life["id"]
        assert [crumb["name"] for crumb in focused["breadcrumb"]] == [
            "Life",
            "Goal",
            "Task",
        ]

        read = ai.get("/api/ai/focus", headers=ai_headers)
        assert read.json()["node_id"] == task["id"]

        by_ai = ai.post(
            "/api/ai/focus",
            headers=ai_headers,
            json={"node_type": "endeavour", "node_id": life["id"]},
        )
        assert by_ai.status_code == 200
        assert by_ai.json()["item"] is None
        assert [crumb["name"] for crumb in by_ai.json()["breadcrumb"]] == ["Life"]

        with db.begin() as conn:
            assert conn.scalar(select(func.count()).select_from(ai_focus)) == 1
        ai.post(
            "/api/ai/focus",
            headers=ai_headers,
            json={"node_type": "item", "node_id": task["id"]},
        )
        with db.begin() as conn:
            assert conn.scalar(select(func.count()).select_from(ai_focus)) == 1

        assert (
            ai.post(
                "/api/ai/focus",
                headers=ai_headers,
                json={"node_type": "item", "node_id": str(uuid4())},
            ).status_code
            == 404
        )
        assert (
            ai.post(
                "/api/ai/focus",
                headers=ai_headers,
                json={"node_type": "item", "node_id": str(foreign_item)},
            ).status_code
            == 404
        )
        assert (
            ai.post(
                "/api/ai/focus",
                headers=ai_headers,
                json={"node_type": "endeavour", "node_id": str(foreign_container)},
            ).status_code
            == 404
        )
        assert (
            ai.post(
                "/api/ai/focus",
                headers=ai_headers,
                json={"node_type": "project", "node_id": task["id"]},
            ).status_code
            == 422
        )
        assert (
            ai.post(
                "/api/ai/focus",
                headers=ai_headers,
                json={"node_type": "item", "node_id": task["id"], "wat": 1},
            ).status_code
            == 422
        )
        assert (
            ai.post(
                "/api/ai/focus",
                headers={"Origin": "http://localhost:3000", "X-HQ-Request": "1"},
                json={"node_type": "item", "node_id": task["id"]},
            ).status_code
            == 401
        )
        cleared = owner_api.request(
            "DELETE",
            "/api/ai/focus",
            headers={"Origin": "http://localhost:3000", "X-HQ-Request": "1"},
            json={},
        )
        assert cleared.status_code == 200 and cleared.json() == {"cleared": True}
        assert ai.get("/api/ai/focus", headers=ai_headers).json() is None
        assert (
            owner_api.request(
                "DELETE",
                "/api/ai/focus",
                headers={"Origin": "http://localhost:3000"},
                json={},
            ).status_code
            == 403
        )


@patch.dict("os.environ", ENV)
def test_read_endpoints() -> None:
    db, _token = build()
    foreign_container, foreign_item = add_foreign(db)
    with patch.object(database, "engine", return_value=db):
        c = TestClient(app, base_url="http://localhost")
        life = make_container(c, name="Career")
        other = make_container(c, name="Learning")
        goal = make_item(c, life, kind="goal", name="Publish")
        milestone = make_item(
            c, life, kind="milestone", name="Draft", parent_item_id=goal["id"]
        )
        task = make_item(
            c,
            life,
            kind="task",
            name="Write",
            parent_item_id=milestone["id"],
            due_at=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
        )
        make_item(
            c,
            life,
            kind="task",
            name="Later",
            due_at=(datetime.now(UTC) + timedelta(days=3)).isoformat(),
        )
        done = make_item(
            c,
            life,
            kind="task",
            name="Finished",
            status="done",
            due_at=(datetime.now(UTC) - timedelta(days=2)).isoformat(),
        )
        gym = make_item(c, other, kind="commitment", name="Gym", times_per_week=2)
        c.post(f"/api/ai/items/{gym['id']}/checkin", headers=ai_headers, json={})
        archived = make_container(c, name="Archived")
        c.post(
            f"/api/ai/endeavours/{archived['id']}/archive", headers=ai_headers, json={}
        )

        tree = c.get("/api/ai/tree", headers=ai_headers).json()
        names = [row["name"] for row in tree["endeavours"]]
        assert names[0] == "General" and "Career" in names and "Learning" in names
        career = next(row for row in tree["endeavours"] if row["name"] == "Career")
        assert {item["name"] for item in career["items"]} == {
            "Publish",
            "Draft",
            "Write",
            "Later",
            "Finished",
        }

        one = c.get(f"/api/ai/endeavours/{life['id']}", headers=ai_headers).json()
        assert one["name"] == "Career" and len(one["items"]) == 5
        assert (
            c.get(f"/api/ai/endeavours/{uuid4()}", headers=ai_headers).status_code
            == 404
        )
        assert (
            c.get(
                f"/api/ai/endeavours/{foreign_container}", headers=ai_headers
            ).status_code
            == 404
        )

        detail = c.get(f"/api/ai/items/{goal['id']}", headers=ai_headers).json()
        assert detail["item"]["name"] == "Publish"
        assert detail["container"]["id"] == life["id"]
        assert detail["parent"] is None
        assert [child["name"] for child in detail["children"]] == ["Draft"]
        assert [crumb["name"] for crumb in detail["breadcrumb"]] == [
            "Career",
            "Publish",
        ]
        leaf = c.get(f"/api/ai/items/{task['id']}", headers=ai_headers).json()
        assert leaf["parent"]["name"] == "Draft"
        assert [crumb["name"] for crumb in leaf["breadcrumb"]] == [
            "Career",
            "Publish",
            "Draft",
            "Write",
        ]
        assert c.get(f"/api/ai/items/{uuid4()}", headers=ai_headers).status_code == 404
        assert (
            c.get(f"/api/ai/items/{foreign_item}", headers=ai_headers).status_code
            == 404
        )

        found = c.get(
            "/api/ai/search", headers=ai_headers, params={"q": "draft"}
        ).json()
        assert {row["name"] for row in found["items"]} == {"Draft"}
        containers = c.get(
            "/api/ai/search", headers=ai_headers, params={"q": "care"}
        ).json()
        assert [row["name"] for row in containers["endeavours"]] == ["Career"]
        assert (
            c.get(
                "/api/ai/search", headers=ai_headers, params={"q": "archived"}
            ).json()["endeavours"]
            == []
        )
        assert c.get("/api/ai/search", headers=ai_headers).status_code == 422

        due = c.get("/api/ai/due", headers=ai_headers).json()["tasks"]
        assert [row["item"]["name"] for row in due] == ["Write"]
        assert [crumb["name"] for crumb in due[0]["breadcrumb"]] == [
            "Career",
            "Publish",
            "Draft",
            "Write",
        ]

        week = c.get("/api/ai/week", headers=ai_headers).json()["commitments"]
        assert len(week) == 1
        assert week[0]["item"]["id"] == gym["id"]
        assert week[0]["this_week"] == 1 and week[0]["target"] == 2
        assert week[0]["container"]["name"] == "Learning"

        assert done["status"] == "done"
        for route in (
            "/api/ai/tree",
            f"/api/ai/endeavours/{life['id']}",
            f"/api/ai/items/{goal['id']}",
            "/api/ai/search?q=a",
            "/api/ai/due",
            "/api/ai/week",
        ):
            assert c.get(route).status_code == 401


@patch.dict("os.environ", ENV)
def test_write_paths() -> None:
    db, _token = build()
    foreign_container, foreign_item = add_foreign(db)
    with patch.object(database, "engine", return_value=db):
        c = TestClient(app, base_url="http://localhost")
        life = make_container(c, name="Life")
        other = make_container(c, name="Other")
        goal = make_item(c, life, kind="goal", name="Goal")
        project = make_item(c, life, kind="project", name="Project")
        milestone = make_item(
            c, life, kind="milestone", name="Milestone", parent_item_id=goal["id"]
        )
        task = make_item(
            c, life, kind="task", name="Task", parent_item_id=milestone["id"]
        )

        edited = c.patch(
            f"/api/ai/endeavours/{life['id']}",
            headers=ai_headers,
            json={"name": "Life & work", "why": "Matters"},
        )
        assert edited.status_code == 200, edited.text
        assert edited.json()["name"] == "Life & work"
        assert (
            c.patch(
                f"/api/ai/endeavours/{foreign_container}",
                headers=ai_headers,
                json={"name": "Mine"},
            ).status_code
            == 404
        )
        general = next(
            row
            for row in c.get("/api/ai/tree", headers=ai_headers).json()["endeavours"]
            if row["is_general"]
        )
        assert (
            c.patch(
                f"/api/ai/endeavours/{general['id']}",
                headers=ai_headers,
                json={"name": "Home"},
            ).status_code
            == 409
        )
        assert (
            c.post(
                f"/api/ai/endeavours/{general['id']}/archive",
                headers=ai_headers,
                json={},
            ).status_code
            == 409
        )

        moved = c.post(
            f"/api/ai/items/{task['id']}/move",
            headers=ai_headers,
            json={"parent_item_id": project["id"]},
        )
        assert moved.status_code == 200, moved.text
        assert moved.json()["parent_item_id"] == project["id"]
        crossed = c.post(
            f"/api/ai/items/{task['id']}/move",
            headers=ai_headers,
            json={"endeavour_id": other["id"], "parent_item_id": None},
        )
        assert crossed.json()["endeavour_id"] == other["id"]
        top = c.post(
            f"/api/ai/items/{task['id']}/move",
            headers=ai_headers,
            json={"parent_item_id": None},
        )
        assert top.status_code == 200 and top.json()["parent_item_id"] is None
        assert (
            c.post(
                f"/api/ai/items/{milestone['id']}/move",
                headers=ai_headers,
                json={"parent_item_id": None},
            ).status_code
            == 422
        )
        assert (
            c.post(
                f"/api/ai/items/{task['id']}/move",
                headers=ai_headers,
                json={"parent_item_id": task["id"]},
            ).status_code
            == 409
        )

        changed = c.patch(
            f"/api/ai/items/{goal['id']}",
            headers=ai_headers,
            json={"priority": 2, "status": "done"},
        )
        assert changed.status_code == 200
        assert changed.json()["completed_at"] is not None
        assert (
            c.patch(
                f"/api/ai/items/{goal['id']}",
                headers=ai_headers,
                json={"kind": "task"},
            ).status_code
            == 422
        )

        archived_item = c.post(
            f"/api/ai/items/{goal['id']}/archive", headers=ai_headers, json={}
        )
        assert archived_item.json()["archived"] is True
        restored_item = c.post(
            f"/api/ai/items/{goal['id']}/restore", headers=ai_headers, json={}
        )
        assert restored_item.json()["archived"] is False

        archived_container = c.post(
            f"/api/ai/endeavours/{other['id']}/archive", headers=ai_headers, json={}
        )
        assert archived_container.json()["archived"] is True
        assert (
            c.post(
                f"/api/ai/endeavours/{other['id']}/restore",
                headers=ai_headers,
                json={},
            ).json()["archived"]
            is False
        )

        gym = make_item(c, life, kind="commitment", name="Gym", times_per_week=2)
        checked = c.post(
            f"/api/ai/items/{gym['id']}/checkin", headers=ai_headers, json={}
        )
        assert checked.status_code == 200 and len(checked.json()["checkin_dates"]) == 1
        undone = c.request(
            "DELETE",
            f"/api/ai/items/{gym['id']}/checkin",
            headers=ai_headers,
            json={},
        )
        assert undone.status_code == 200 and undone.json()["checkin_dates"] == []
        assert (
            c.post(
                f"/api/ai/items/{goal['id']}/checkin", headers=ai_headers, json={}
            ).status_code
            == 422
        )
        c.patch(
            f"/api/ai/items/{gym['id']}",
            headers=ai_headers,
            json={"status": "paused"},
        )
        assert (
            c.post(
                f"/api/ai/items/{gym['id']}/checkin", headers=ai_headers, json={}
            ).status_code
            == 409
        )

        reading = make_item(c, life, kind="task", name="Reading")
        linked = c.post(
            f"/api/ai/items/{gym['id']}/links",
            headers=ai_headers,
            json={"target_id": reading["id"]},
        )
        assert linked.status_code == 201
        assert linked.json()["linked_ids"] == [reading["id"]]
        unlinked = c.request(
            "DELETE",
            f"/api/ai/items/{gym['id']}/links/{reading['id']}",
            headers=ai_headers,
            json={},
        )
        assert unlinked.status_code == 200 and unlinked.json()["linked_ids"] == []

        # Parent matrix, kind and owner isolation.
        assert (
            c.post(
                "/api/ai/items",
                headers=ai_headers,
                json={
                    "endeavour_id": life["id"],
                    "kind": "task",
                    "name": "Bad",
                    "parent_item_id": task["id"],
                },
            ).status_code
            == 422
        )
        assert (
            c.post(
                "/api/ai/items",
                headers=ai_headers,
                json={
                    "endeavour_id": life["id"],
                    "kind": "epic",
                    "name": "Bad",
                },
            ).status_code
            == 422
        )
        assert (
            c.post(
                "/api/ai/items",
                headers=ai_headers,
                json={
                    "endeavour_id": life["id"],
                    "kind": "milestone",
                    "name": "Bad",
                },
            ).status_code
            == 422
        )
        assert (
            c.post(
                "/api/ai/items",
                headers=ai_headers,
                json={
                    "endeavour_id": life["id"],
                    "kind": "commitment",
                    "name": "Bad",
                },
            ).status_code
            == 422
        )
        assert (
            c.post(
                "/api/ai/items",
                headers=ai_headers,
                json={
                    "endeavour_id": str(foreign_container),
                    "kind": "task",
                    "name": "Bad",
                },
            ).status_code
            == 404
        )
        assert (
            c.patch(
                f"/api/ai/items/{foreign_item}",
                headers=ai_headers,
                json={"name": "Mine"},
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"/api/ai/items/{foreign_item}/archive",
                headers=ai_headers,
                json={},
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"/api/ai/items/{foreign_item}/checkin",
                headers=ai_headers,
                json={},
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"/api/ai/items/{gym['id']}/links",
                headers=ai_headers,
                json={"target_id": str(foreign_item)},
            ).status_code
            == 404
        )
        far = make_item(c, other, kind="task", name="Far away")
        assert (
            c.post(
                f"/api/ai/items/{gym['id']}/links",
                headers=ai_headers,
                json={"target_id": far["id"]},
            ).status_code
            == 422
        )
        assert (
            c.patch(
                f"/api/ai/endeavours/{uuid4()}",
                headers=ai_headers,
                json={"name": "Missing"},
            ).status_code
            == 404
        )


@patch.dict("os.environ", ENV)
def test_audit_rows() -> None:
    db, _token = build()
    foreign_container, _ = add_foreign(db)
    with patch.object(database, "engine", return_value=db):
        c = TestClient(app, base_url="http://localhost")
        life = make_container(c, name="Life")
        goal = make_item(c, life, kind="goal", name="Goal")
        task = make_item(c, life, kind="task", name="Task")
        c.patch(
            f"/api/ai/items/{task['id']}",
            headers=ai_headers,
            json={"name": "Renamed"},
        )
        c.post(f"/api/ai/items/{task['id']}/archive", headers=ai_headers, json={})
        c.post(f"/api/ai/items/{task['id']}/restore", headers=ai_headers, json={})
        gym = make_item(c, life, kind="commitment", name="Gym", times_per_week=1)
        c.post(f"/api/ai/items/{gym['id']}/checkin", headers=ai_headers, json={})
        c.request(
            "DELETE",
            f"/api/ai/items/{gym['id']}/checkin",
            headers=ai_headers,
            json={},
        )
        c.post(
            f"/api/ai/items/{gym['id']}/links",
            headers=ai_headers,
            json={"target_id": task["id"]},
        )
        c.request(
            "DELETE",
            f"/api/ai/items/{gym['id']}/links/{task['id']}",
            headers=ai_headers,
            json={},
        )
        c.post(
            f"/api/ai/items/{task['id']}/move",
            headers=ai_headers,
            json={"parent_item_id": goal["id"]},
        )
        # A refused write is audited too.
        refused = c.post(
            "/api/ai/items",
            headers=ai_headers,
            json={
                "endeavour_id": life["id"],
                "kind": "task",
                "name": "Bad",
                "parent_item_id": task["id"],
            },
        )
        assert refused.status_code == 422
        assert (
            c.patch(
                f"/api/ai/items/{uuid4()}", headers=ai_headers, json={"name": "No"}
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"/api/ai/endeavours/{foreign_container}/archive",
                headers=ai_headers,
                json={},
            ).status_code
            == 404
        )

        rows = audit_rows(db)
        tools = {row.tool for row in rows}
        assert {
            "create_endeavour",
            "create_item",
            "update_item",
            "archive_item",
            "restore_item",
            "check_in",
            "undo_check_in",
            "link_items",
            "unlink_items",
            "move_item",
        } <= tools
        successes = {row.tool: row.success for row in rows}
        assert successes["create_endeavour"] is True
        failures = [row for row in rows if not row.success]
        assert failures
        assert {row.node_type for row in rows if row.node_type} <= {
            "endeavour",
            "item",
        }
        assert any(
            row.node_id == UUID(task["id"]) and row.tool == "update_item"
            for row in rows
        )
        assert any("422" in row.result_summary for row in failures)
        assert any("404" in row.result_summary for row in failures)
        assert all(row.result_summary for row in rows)
        for row in rows:
            serialised = f"{row.request}{row.result_summary}"
            assert AI_TOKEN not in serialised
            assert "Bearer" not in serialised


@patch.dict("os.environ", ENV)
def test_ai_notes_and_focus(
    world: tuple[Engine, str, TestClient, Path],
) -> None:
    _db, _token, client, vault = world
    container = make_container(client, name="Writing")
    item = make_item(client, container, kind="goal", name="Book")

    created = client.post(
        "/api/ai/notes",
        headers=ai_headers,
        json={
            "title": "Live",
            "body": "Secret body",
            "endeavour_id": container["id"],
        },
    )
    assert created.status_code == 201, created.text
    detail = created.json()
    assert detail["title"] == "Live" and detail["body"] == "Secret body"
    assert (vault / detail["path"]).is_file()

    searched = client.get("/api/ai/notes", headers=ai_headers, params={"q": "secret"})
    assert searched.status_code == 200
    assert [row["id"] for row in searched.json()["notes"]] == [detail["id"]]
    assert (
        client.get("/api/ai/notes", headers=ai_headers, params={"q": "absent"}).json()[
            "notes"
        ]
        == []
    )

    read = client.get(f"/api/ai/notes/{detail['id']}", headers=ai_headers)
    assert read.status_code == 200
    assert read.json()["content"] == detail["content"]
    assert client.get("/api/ai/notes/not-a-note", headers=ai_headers).status_code == 404

    updated = client.patch(
        f"/api/ai/notes/{detail['id']}",
        headers=ai_headers,
        json={"body": "Changed", "expected_etag": detail["etag"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["body"] == "Changed"

    # Full-text search reads the body, not only the summary excerpt.
    deep = client.post(
        "/api/ai/notes",
        headers=ai_headers,
        json={"title": "Deep", "body": "Intro\n\nUnique xylophone phrase"},
    )
    assert deep.status_code == 201, deep.text
    assert [
        row["id"]
        for row in client.get(
            "/api/ai/notes", headers=ai_headers, params={"q": "xylophone"}
        ).json()["notes"]
    ] == [deep.json()["id"]]

    # A direct item note appears only for that item.
    item_note = client.post(
        "/api/ai/notes",
        headers=ai_headers,
        json={"title": "Item note", "item_id": item["id"]},
    )
    assert item_note.status_code == 201, item_note.text
    item_focus = client.post(
        "/api/ai/focus",
        headers=ai_headers,
        json={"node_type": "item", "node_id": item["id"]},
    )
    assert [row["title"] for row in item_focus.json()["notes"]] == ["Item note"]

    # An Endeavour focus rolls up direct and item notes.
    focus = client.post(
        "/api/ai/focus",
        headers=ai_headers,
        json={"node_type": "endeavour", "node_id": container["id"]},
    )
    assert focus.status_code == 200
    assert [row["title"] for row in focus.json()["notes"]] == [
        "Item note",
        "Live",
    ]

    client.post(f"/api/ai/items/{item['id']}/archive", headers=ai_headers, json={})
    archived_focus = client.post(
        "/api/ai/focus",
        headers=ai_headers,
        json={"node_type": "endeavour", "node_id": container["id"]},
    )
    assert [row["title"] for row in archived_focus.json()["notes"]] == ["Live"]


@patch.dict("os.environ", ENV)
def test_ai_note_auth_conflict_and_audit(
    world: tuple[Engine, str, TestClient, Path],
) -> None:
    db, token, client, _vault = world
    container = make_container(client, name="Writing")
    created = client.post(
        "/api/ai/notes",
        headers=ai_headers,
        json={"title": "Live", "body": "Secret body", "endeavour_id": container["id"]},
    )
    assert created.status_code == 201, created.text
    detail = created.json()

    owner = owner_client(token)
    owner_headers = {"Origin": "http://localhost:3000", "X-HQ-Request": "1"}
    assert (
        owner.get(
            "/api/ai/notes", headers={"Origin": "http://localhost:3000"}
        ).status_code
        == 401
    )
    assert (
        owner.post(
            "/api/ai/notes", headers=owner_headers, json={"title": "No", "body": "No"}
        ).status_code
        == 401
    )
    assert client.get("/api/notes", headers=ai_headers).status_code == 401
    assert (
        client.post(
            "/api/notes", headers=ai_headers, json={"title": "No", "body": "No"}
        ).status_code
        == 401
    )
    assert (
        client.patch(
            f"/api/notes/{detail['id']}",
            headers=ai_headers,
            json={"body": "No", "expected_etag": detail["etag"]},
        ).status_code
        == 401
    )

    stale = client.patch(
        f"/api/ai/notes/{detail['id']}",
        headers=ai_headers,
        json={"body": "Nope", "expected_etag": "stale"},
    )
    assert stale.status_code == 409
    assert (
        client.get(f"/api/ai/notes/{detail['id']}", headers=ai_headers).json()["body"]
        == "Secret body"
    )

    updated = client.patch(
        f"/api/ai/notes/{detail['id']}",
        headers=ai_headers,
        json={"body": "Changed", "expected_etag": detail["etag"]},
    )
    assert updated.status_code == 200, updated.text

    rows = [row for row in audit_rows(db) if row.node_type == "note"]
    assert {"create_note", "update_note"} <= {row.tool for row in rows}
    assert any(not row.success for row in rows)
    create_row = next(row for row in rows if row.tool == "create_note" and row.success)
    assert create_row.request["path"] == detail["path"]
    assert create_row.request["title"] == "Live"
    assert create_row.request["bytes"] == len("Secret body")
    for row in rows:
        serialised = json.dumps(row.request)
        assert "Secret body" not in serialised
        assert "Changed" not in serialised
        assert "Nope" not in serialised


@patch.dict("os.environ", ENV)
def test_ai_note_write_audits_oserror(
    world: tuple[Engine, str, TestClient, Path],
) -> None:
    db, _token, client, _vault = world
    body = "Secret body that must never be audited"
    with patch.object(note_store, "create_note", side_effect=OSError("disk full")):
        response = client.post(
            "/api/ai/notes",
            headers=ai_headers,
            json={"title": "Failing", "body": body},
        )
    assert response.status_code == 503, response.text
    rows = [row for row in audit_rows(db) if row.tool == "create_note"]
    assert len(rows) == 1
    row = rows[0]
    assert row.success is False
    assert "503" in row.result_summary
    assert json.dumps(row.request) == "{}"
    assert body not in f"{row.request}{row.result_summary}"


def test_readiness_requires_ai_tables() -> None:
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
    assert "ai_audit" in fake.connection.statements[0]
    assert "ai_focus" in fake.connection.statements[0]


class Provider:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()


def provider(
    spent: float, limit: float = 6.35, reset: str = "2027-01-01T00:00:00.000Z"
) -> Provider:
    return Provider(
        {
            "data": {
                "usage_monthly": spent,
                "limit": limit,
                "limit_remaining": limit - spent,
                "limit_reset": "monthly",
                "effective_budget": {"resets_at": reset},
            }
        }
    )


def test_usage_requires_owner_session() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        assert (
            TestClient(app, base_url="http://localhost")
            .get("/api/ai/usage")
            .status_code
            == 401
        )
        assert owner_client(token).get("/api/ai/usage").status_code == 200


@pytest.mark.parametrize(
    ("spent", "warning"),
    [(1.0, None), (2.5, "50"), (3.75, "75"), (4.5, "90"), (5.1, "over")],
)
def test_usage_reports_budget_and_thresholds(
    spent: float, warning: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    db, token = build()
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("HQ_AI_MONTHLY_BUDGET_GBP", "5")
    monkeypatch.setenv("HQ_GBP_USD_RATE", "1")
    ai._usage_cache = None
    ai._usage_cached_at = None
    with (
        patch.object(database, "engine", return_value=db),
        patch("app.ai.urllib.request.urlopen", return_value=provider(spent)),
    ):
        body = owner_client(token).get("/api/ai/usage").json()
    assert body["configured"] is True
    assert body["spent_gbp"] == spent
    assert body["warning"] == warning


def test_usage_hides_when_key_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    db, token = build()
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with patch.object(database, "engine", return_value=db):
        body = owner_client(token).get("/api/ai/usage").json()
    assert body["configured"] is False
    assert body["budget_gbp"] is None


def test_usage_caches_provider_for_five_minutes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, token = build()
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    ai._usage_cache = None
    ai._usage_cached_at = None
    with (
        patch.object(database, "engine", return_value=db),
        patch("app.ai.urllib.request.urlopen", return_value=provider(1)) as get,
    ):
        c = owner_client(token)
        c.get("/api/ai/usage")
        c.get("/api/ai/usage")
    assert get.call_count == 1


def test_usage_serves_stale_data_on_provider_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, token = build()
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    with (
        patch.object(database, "engine", return_value=db),
        patch("app.ai.urllib.request.urlopen", return_value=provider(1)),
    ):
        c = owner_client(token)
        c.get("/api/ai/usage")
    ai._usage_cached_at = datetime.now(UTC) - timedelta(minutes=6)
    with (
        patch.object(database, "engine", return_value=db),
        patch(
            "app.ai.urllib.request.urlopen", side_effect=urllib.error.URLError("down")
        ),
    ):
        body = c.get("/api/ai/usage").json()
    assert body["stale"] is True


def test_usage_503_when_provider_fails_without_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, token = build()
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    ai._usage_cache = None
    ai._usage_cached_at = None
    with (
        patch.object(database, "engine", return_value=db),
        patch(
            "app.ai.urllib.request.urlopen", side_effect=urllib.error.URLError("down")
        ),
    ):
        assert owner_client(token).get("/api/ai/usage").status_code == 503


def test_usage_tolerates_null_provider_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, token = build()
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    payload = Provider(
        {
            "data": {
                "usage_monthly": None,
                "limit": None,
                "limit_remaining": None,
                "limit_reset": None,
            }
        }
    )
    with (
        patch.object(database, "engine", return_value=db),
        patch("app.ai.urllib.request.urlopen", return_value=payload),
    ):
        body = owner_client(token).get("/api/ai/usage").json()
    assert body["configured"] is True
    assert body["spent_gbp"] == 0
    assert body["limit_usd"] is None
    assert body["resets_at"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {"data": []},
        {"data": "not a mapping"},
        {"data": {"usage_monthly": 1, "limit": "not a number"}},
    ],
)
def test_usage_tolerates_a_malformed_provider_payload(
    payload: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    db, token = build()
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    with (
        patch.object(database, "engine", return_value=db),
        patch("app.ai.urllib.request.urlopen", return_value=Provider(payload)),
    ):
        assert owner_client(token).get("/api/ai/usage").status_code == 503


def test_ai_page_tools_read_finance_and_write_travel(
    world: tuple[Engine, str, TestClient, Path],
) -> None:
    _db, token, client, _vault = world
    owner = owner_client(token)
    write = {
        "Origin": "http://localhost:3000",
        "X-HQ-Request": "1",
        "Content-Type": "application/json",
    }
    account = owner.post(
        "/api/finance/accounts",
        headers=write,
        json={"nickname": "AI account", "bank_name": "Revolut"},
    )
    assert account.status_code == 201, account.text
    overview = client.get("/api/ai/finance/overview?month=2026-12", headers=ai_headers)
    assert overview.status_code == 200, overview.text
    assert overview.json()["currency"] == "GBP"

    trip = client.post(
        "/api/ai/travel/trips",
        headers=ai_headers,
        json={
            "name": "AI trip",
            "destination": "Lisbon",
            "kind": "trip",
            "travelers": "Toni, Sam",
            "visa_status": "not_started",
            "documents": ["Passport", "Insurance"],
            "itinerary": [{"day": "Day 1", "title": "Arrive", "note": ""}],
        },
    )
    assert trip.status_code == 201, trip.text
    assert len(trip.json()["documents"]) == 2
    assert trip.json()["itinerary"][0]["title"] == "Arrive"
    updated = client.patch(
        f"/api/ai/travel/trips/{trip.json()['id']}",
        headers=ai_headers,
        json={"visa_status": "submitted"},
    )
    assert updated.status_code == 200
    assert updated.json()["visa_status"] == "submitted"
    assert client.get("/api/ai/travel/trips", headers=ai_headers).status_code == 200

    report = client.post("/api/ai/reports/daily", headers=ai_headers, json={})
    assert report.status_code == 201, report.text
    listed = client.get("/api/ai/reports", headers=ai_headers)
    assert listed.status_code == 200
    assert listed.json()[0]["kind"] == "daily"
