import secrets
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, func, select
from sqlalchemy.pool import StaticPool

from app import database, owner
from app.endeavours import checkins as checkins_table
from app.endeavours import endeavour_items as items_table
from app.endeavours import endeavours as endeavours_table
from app.endeavours import ensure_general
from app.endeavours import links as links_table
from app.main import app

path = "/api/endeavours"
items_path = "/api/items"
headers = {"Origin": "http://localhost:3000", "X-HQ-Request": "1"}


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


def make_container(c: TestClient, **fields: object) -> Any:
    response = c.post(path, headers=headers, json=fields)
    assert response.status_code == 201, response.text
    return response.json()


def make_item(c: TestClient, container: dict[str, Any], **fields: object) -> Any:
    response = c.post(
        items_path,
        headers=headers,
        json=dict(fields, endeavour_id=container["id"]),
    )
    assert response.status_code == 201, response.text
    return response.json()


def general(c: TestClient) -> dict[str, Any]:
    return next(row for row in c.get(path, headers=headers).json() if row["is_general"])


def move(
    c: TestClient,
    node: dict[str, Any],
    parent: dict[str, Any] | None,
    container: dict[str, Any] | None = None,
) -> Any:
    payload: dict[str, object] = {"parent_item_id": parent["id"] if parent else None}
    if container:
        payload["endeavour_id"] = container["id"]
    return c.post(f"{items_path}/{node['id']}/move", headers=headers, json=payload)


def london_today() -> date:
    return datetime.now(ZoneInfo("Europe/London")).date()


def moment(value: str) -> datetime:
    return datetime.fromisoformat(value)


def add_foreign_container(db: Engine, container_id: UUID, user_id: int = 2) -> None:
    with db.begin() as conn:
        conn.execute(
            endeavours_table.insert().values(
                id=container_id,
                user_id=user_id,
                name="Foreign",
                sort_order=0,
                is_general=False,
            )
        )


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_guards() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        for route, body in (
            (path, {"name": "Work"}),
            (items_path, {"name": "Task", "kind": "task"}),
        ):
            assert (
                c.post(
                    route, json=body, headers={"Origin": headers["Origin"]}
                ).status_code
                == 403
            )
            assert (
                c.post(
                    route,
                    json=body,
                    headers={"Origin": "https://evil.invalid", "X-HQ-Request": "1"},
                ).status_code
                == 403
            )
        assert c.get(path, headers={"host": "evil.invalid"}).status_code == 400
        anonymous = client(db)
        assert anonymous.get(path, headers=headers).status_code == 401
        assert anonymous.get(items_path, headers=headers).status_code == 401
        assert (
            anonymous.post(
                items_path,
                json={"name": "Task", "kind": "task", "endeavour_id": str(uuid4())},
                headers=headers,
            ).status_code
            == 401
        )


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_container_lifecycle_and_general() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        listed = c.get(path, headers=headers).json()
        assert len(listed) == 1
        seeded = listed[0]
        assert seeded["name"] == "General" and seeded["is_general"] is True
        assert seeded["sort_order"] == 0 and seeded["item_count"] == 0

        career = make_container(
            c,
            name="Career",
            why="Work that matters",
            description="Paid work",
            colour="#699edd",
            icon="Briefcase",
            review_cadence="weekly",
            next_review_on="2020-01-01",
        )
        assert career["name"] == "Career" and career["archived"] is False
        assert career["why"] == "Work that matters"
        assert career["colour"] == "#699edd"
        assert career["icon"] == "Briefcase"
        assert career["review_cadence"] == "weekly"
        assert career["review_due"] is True
        assert career["sort_order"] == 1
        assert moment(career["created_at"]).tzinfo is not None
        assert moment(career["updated_at"]).tzinfo is not None

        assert c.post(path, headers=headers, json={"name": "career"}).status_code == 409
        assert (
            c.post(path, headers=headers, json={"name": "general"}).status_code == 409
        )
        assert (
            c.post(
                path, headers=headers, json={"name": "Bad", "colour": "red"}
            ).status_code
            == 422
        )
        assert c.post(path, headers=headers, json={"name": "  "}).status_code == 422
        assert (
            c.post(
                path,
                headers=headers,
                json={"name": "Bad cadence", "review_cadence": "hourly"},
            ).status_code
            == 422
        )
        assert (
            c.post(path, headers=headers, json={"name": "Extra", "wat": 1}).status_code
            == 422
        )
        learning = make_container(c, name="Learning")
        assert learning["sort_order"] == 2

        assert [row["name"] for row in c.get(path, headers=headers).json()] == [
            "General",
            "Career",
            "Learning",
        ]
        assert (
            c.get(f"{path}/{career['id']}", headers=headers).json()["name"] == "Career"
        )

        edited = c.patch(
            f"{path}/{career['id']}",
            headers=headers,
            json={"name": "Career & work", "status": "paused"},
        )
        assert edited.status_code == 200
        assert edited.json()["name"] == "Career & work"
        assert edited.json()["status"] == "paused"
        assert (
            c.patch(
                f"{path}/{career['id']}",
                headers=headers,
                json={"name": "learning"},
            ).status_code
            == 409
        )
        assert (
            c.patch(f"{path}/{career['id']}", headers=headers, json={}).json()["name"]
            == "Career & work"
        )
        assert (
            c.patch(
                f"{path}/{career['id']}", headers=headers, json={"name": None}
            ).status_code
            == 422
        )
        assert (
            c.patch(
                f"{path}/{career['id']}", headers=headers, json={"status": "done"}
            ).status_code
            == 422
        )

        assert (
            c.patch(
                f"{path}/{seeded['id']}", headers=headers, json={"name": "Home"}
            ).status_code
            == 409
        )
        assert (
            c.post(
                f"{path}/{seeded['id']}/archive", headers=headers, json={}
            ).status_code
            == 409
        )
        assert (
            c.post(
                f"{path}/{seeded['id']}/restore", headers=headers, json={}
            ).status_code
            == 409
        )

        assert (
            c.post(f"{path}/{career['id']}/archive", headers=headers, json={}).json()[
                "archived"
            ]
            is True
        )
        duplicate = make_container(c, name="Career & work")
        assert duplicate["archived"] is False
        assert (
            c.post(
                f"{path}/{career['id']}/restore", headers=headers, json={}
            ).status_code
            == 409
        )
        c.post(f"{path}/{duplicate['id']}/archive", headers=headers, json={})
        assert (
            c.post(f"{path}/{career['id']}/restore", headers=headers, json={}).json()[
                "archived"
            ]
            is False
        )

        assert (
            c.patch(
                f"{path}/{uuid4()}", headers=headers, json={"name": "Nope"}
            ).status_code
            == 404
        )
        assert (
            c.post(f"{path}/{uuid4()}/archive", headers=headers, json={}).status_code
            == 404
        )
        assert c.get(f"{path}/{uuid4()}", headers=headers).status_code == 404

        with db.begin() as conn:
            conn.execute(
                owner.sessions.update().values(
                    expires_at=datetime.now(UTC) - timedelta(seconds=1)
                )
            )
        assert c.get(path, headers=headers).status_code == 401


def test_general_creation_survives_a_concurrent_first_request(
    tmp_path: Path,
) -> None:
    # The dashboard fetches containers and items together, so on a fresh account
    # both requests can miss General and race to insert it. Force the other
    # insert to win while this transaction is between its select and insert.
    url = f"sqlite:///{tmp_path / 'general-race.db'}"
    db = create_engine(url)
    owner.metadata.create_all(db)
    with db.begin() as conn:
        conn.execute(owner.access.insert().values(id=1, failures=0))
    rival = create_engine(url)
    raced = False

    def create_rival(
        conn: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        nonlocal raced
        if raced or not statement.lstrip().upper().startswith("INSERT INTO ENDEAVOURS"):
            return
        raced = True
        with rival.begin() as other:
            other.execute(
                endeavours_table.insert().values(
                    user_id=owner.OWNER_ID,
                    name="General",
                    why="",
                    description="",
                    colour="#5ab9fc",
                    icon="Layers",
                    review_cadence="none",
                    status="active",
                    sort_order=0,
                    is_general=True,
                )
            )

    event.listen(db, "before_cursor_execute", create_rival)
    with db.begin() as conn:
        row = ensure_general(conn)
        assert row["name"] == "General"
        assert row["is_general"] is True
    assert raced
    with db.connect() as conn:
        assert (
            conn.scalar(
                select(func.count())
                .select_from(endeavours_table)
                .where(endeavours_table.c.is_general.is_(True))
            )
            == 1
        )


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_container_owner_isolation() -> None:
    db, token = build()
    other = uuid4()
    add_foreign_container(db, other)
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        listed = c.get(path, headers=headers).json()
        assert [row["is_general"] for row in listed] == [True]
        assert (
            c.patch(
                f"{path}/{other}", headers=headers, json={"name": "Mine"}
            ).status_code
            == 404
        )
        assert (
            c.post(f"{path}/{other}/archive", headers=headers, json={}).status_code
            == 404
        )
        assert c.get(f"{path}/{other}", headers=headers).status_code == 404

        container = general(c)
        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "Sneaky",
                    "kind": "task",
                    "endeavour_id": str(other),
                },
            ).status_code
            == 404
        )
        assert (
            c.get(
                items_path,
                headers=headers,
                params={"endeavour_id": str(other)},
            ).status_code
            == 404
        )
        assert c.get("/api/items", headers=headers).json() == []
        assert container["item_count"] == 0


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_parent_matrix() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        life = make_container(c, name="Life")
        other = make_container(c, name="Other")

        goal = make_item(c, life, name="Goal", kind="goal")
        project = make_item(c, life, name="Project", kind="project")
        milestone = make_item(
            c, life, name="Milestone", kind="milestone", parent_item_id=goal["id"]
        )
        milestone_two = make_item(
            c,
            life,
            name="Milestone 2",
            kind="milestone",
            parent_item_id=project["id"],
        )
        root_task = make_item(c, life, name="Root task", kind="task")
        goal_task = make_item(
            c, life, name="Goal task", kind="task", parent_item_id=goal["id"]
        )
        project_task = make_item(
            c, life, name="Project task", kind="task", parent_item_id=project["id"]
        )
        milestone_task = make_item(
            c,
            life,
            name="Milestone task",
            kind="task",
            parent_item_id=milestone["id"],
        )
        make_item(c, life, name="Root pact", kind="commitment", times_per_week=2)
        make_item(
            c,
            life,
            name="Goal pact",
            kind="commitment",
            parent_item_id=goal["id"],
            times_per_week=2,
        )
        make_item(
            c,
            life,
            name="Project pact",
            kind="commitment",
            parent_item_id=project["id"],
            times_per_week=2,
        )
        make_item(
            c,
            life,
            name="Milestone pact",
            kind="commitment",
            parent_item_id=milestone_two["id"],
            times_per_week=2,
        )

        assert goal["parent_item_id"] is None
        assert project["parent_item_id"] is None
        assert milestone["parent_item_id"] == goal["id"]
        assert root_task["parent_item_id"] is None
        assert goal_task["parent_item_id"] == goal["id"]
        assert project_task["parent_item_id"] == project["id"]
        assert milestone_task["parent_item_id"] == milestone["id"]

        def refused(kind: str, parent: dict[str, Any] | None, **fields: object) -> int:
            payload = dict(
                fields, name=f"Bad {kind} {uuid4()}", kind=kind, endeavour_id=life["id"]
            )
            if parent:
                payload["parent_item_id"] = parent["id"]
            return int(c.post(items_path, headers=headers, json=payload).status_code)

        assert refused("goal", {"id": str(uuid4())}) == 404
        assert refused("goal", goal) == 422
        assert refused("goal", root_task) == 422
        assert refused("project", project) == 422
        assert refused("project", milestone) == 422
        assert refused("milestone", None) == 422
        assert refused("milestone", root_task) == 422
        assert refused("milestone", milestone) == 422
        assert refused("milestone", milestone_two, name="Fine") == 422
        assert refused("task", root_task) == 422
        assert refused("commitment", root_task, times_per_week=2) == 422
        assert refused("commitment", milestone, times_per_week=2) == 201
        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "Bad parent",
                    "kind": "task",
                    "endeavour_id": other["id"],
                    "parent_item_id": goal["id"],
                },
            ).status_code
            == 422
        )
        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "Missing parent",
                    "kind": "task",
                    "endeavour_id": life["id"],
                    "parent_item_id": str(uuid4()),
                },
            ).status_code
            == 404
        )
        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "Epic",
                    "kind": "epic",
                    "endeavour_id": life["id"],
                },
            ).status_code
            == 422
        )


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_sibling_names_and_item_lifecycle() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        life = make_container(c, name="Life")
        other = make_container(c, name="Other")
        goal = make_item(c, life, name="Goal", kind="goal")

        read = make_item(
            c,
            life,
            name="Read",
            kind="task",
            description="Books",
            priority=2,
            due_at="2026-12-20T10:00:00+00:00",
            target_at="2027-01-10T10:00:00+00:00",
        )
        assert read["description"] == "Books" and read["priority"] == 2
        assert read["due_at"].startswith("2026-12-20")
        assert read["target_at"].startswith("2027-01-10")
        assert read["sort_order"] == 2
        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "read",
                    "kind": "task",
                    "endeavour_id": life["id"],
                },
            ).status_code
            == 409
        )
        nested = make_item(c, life, name="Read", kind="task", parent_item_id=goal["id"])
        assert nested["parent_item_id"] == goal["id"]
        elsewhere = make_item(c, other, name="Read", kind="task")
        assert elsewhere["endeavour_id"] == other["id"]

        updated = c.patch(
            f"{items_path}/{read['id']}",
            headers=headers,
            json={"name": "Read more", "status": "done"},
        )
        assert updated.status_code == 200
        assert updated.json()["completed_at"] is not None
        assert moment(updated.json()["updated_at"]) >= moment(read["updated_at"])
        assert moment(updated.json()["created_at"]) == moment(read["created_at"])
        active = c.patch(
            f"{items_path}/{read['id']}",
            headers=headers,
            json={"status": "active"},
        )
        assert active.status_code == 200
        assert active.json()["completed_at"] is None
        assert (
            c.patch(f"{items_path}/{read['id']}", headers=headers, json={}).json()[
                "name"
            ]
            == "Read more"
        )
        assert (
            c.patch(
                f"{items_path}/{read['id']}", headers=headers, json={"name": None}
            ).status_code
            == 422
        )
        assert (
            c.patch(
                f"{items_path}/{read['id']}", headers=headers, json={"kind": "goal"}
            ).status_code
            == 422
        )
        assert c.get(f"{items_path}/{uuid4()}", headers=headers).status_code == 404
        assert (
            c.patch(
                f"{items_path}/{uuid4()}", headers=headers, json={"name": "Nope"}
            ).status_code
            == 404
        )

        listed = {row["id"]: row for row in c.get(items_path, headers=headers).json()}
        assert {read["id"], nested["id"], elsewhere["id"]} <= set(listed)
        only_life = c.get(
            items_path, headers=headers, params={"endeavour_id": life["id"]}
        ).json()
        assert {row["id"] for row in only_life} == {
            goal["id"],
            read["id"],
            nested["id"],
        }
        assert {
            row["id"]
            for row in c.get(f"{path}/{life['id']}/items", headers=headers).json()
        } == {goal["id"], read["id"], nested["id"]}
        life_row = c.get(f"{path}/{life['id']}", headers=headers).json()
        assert life_row["item_count"] == 3
        assert life_row["open_item_count"] == 3
        assert c.get(f"{path}/{uuid4()}/items", headers=headers).status_code == 404

        archived = c.post(
            f"{items_path}/{read['id']}/archive", headers=headers, json={}
        )
        assert archived.status_code == 200 and archived.json()["archived"] is True
        replacement = make_item(c, life, name="Read more", kind="task")
        assert (
            c.post(
                f"{items_path}/{read['id']}/restore", headers=headers, json={}
            ).status_code
            == 409
        )
        c.post(f"{items_path}/{replacement['id']}/archive", headers=headers, json={})
        restored = c.post(
            f"{items_path}/{read['id']}/restore", headers=headers, json={}
        )
        assert restored.status_code == 200 and restored.json()["archived"] is False

        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "Extra",
                    "kind": "task",
                    "endeavour_id": life["id"],
                    "wat": 1,
                },
            ).status_code
            == 422
        )
        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "High",
                    "kind": "task",
                    "endeavour_id": life["id"],
                    "priority": 4,
                },
            ).status_code
            == 422
        )


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_item_owner_isolation() -> None:
    db, token = build()
    foreign = uuid4()
    foreign_item = uuid4()
    add_foreign_container(db, foreign)
    with db.begin() as conn:
        conn.execute(
            items_table.insert().values(
                id=foreign_item,
                user_id=2,
                endeavour_id=foreign,
                kind="task",
                name="Elsewhere",
                sort_order=0,
            )
        )
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        assert c.get(items_path, headers=headers).json() == []
        assert c.get(f"{items_path}/{foreign_item}", headers=headers).status_code == 404
        assert (
            c.patch(
                f"{items_path}/{foreign_item}",
                headers=headers,
                json={"name": "Mine"},
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"{items_path}/{foreign_item}/archive", headers=headers, json={}
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"{items_path}/{foreign_item}/checkin", headers=headers, json={}
            ).status_code
            == 404
        )
        own = make_item(c, general(c), name="Own", kind="task")
        assert (
            c.post(
                f"{items_path}/{own['id']}/links",
                headers=headers,
                json={"target_id": str(foreign_item)},
            ).status_code
            == 404
        )


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_move_and_cycles() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        a = make_container(c, name="A")
        b = make_container(c, name="B")
        goal = make_item(c, a, name="Goal", kind="goal")
        project = make_item(c, a, name="Project", kind="project")
        milestone = make_item(
            c, a, name="Milestone", kind="milestone", parent_item_id=goal["id"]
        )
        task = make_item(c, a, name="Task", kind="task", parent_item_id=milestone["id"])

        moved = move(c, milestone, project)
        assert moved.status_code == 200
        assert moved.json()["parent_item_id"] == project["id"]
        assert moment(moved.json()["updated_at"]) >= moment(milestone["updated_at"])
        assert move(c, milestone, None).status_code == 422
        assert move(c, task, goal).json()["parent_item_id"] == goal["id"]

        crossed = move(c, task, None, container=b)
        assert crossed.status_code == 200
        assert crossed.json()["endeavour_id"] == b["id"]
        assert crossed.json()["parent_item_id"] is None
        assert (
            c.post(
                f"{items_path}/{task['id']}/move",
                headers=headers,
                json={"parent_item_id": goal["id"]},
            ).status_code
            == 422
        )
        back = move(c, task, milestone, container=a)
        assert back.status_code == 200
        assert back.json()["parent_item_id"] == milestone["id"]
        assert back.json()["endeavour_id"] == a["id"]

        assert move(c, goal, goal).status_code == 409
        assert move(c, goal, project).status_code == 422
        assert (
            c.post(
                f"{items_path}/{task['id']}/move",
                headers=headers,
                json={"endeavour_id": str(uuid4()), "parent_item_id": None},
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"{items_path}/{task['id']}/move",
                headers=headers,
                json={"parent_item_id": str(uuid4())},
            ).status_code
            == 404
        )

        read = make_item(c, a, name="Read", kind="task")
        make_item(c, a, name="read", kind="task", parent_item_id=goal["id"])
        assert move(c, read, goal).status_code == 409

        first = make_item(c, a, name="Cycle one", kind="task")
        second = make_item(c, a, name="Cycle two", kind="task")
        with db.begin() as conn:
            conn.execute(
                items_table.update()
                .where(items_table.c.id == UUID(first["id"]))
                .values(parent_item_id=UUID(second["id"]))
            )
            conn.execute(
                items_table.update()
                .where(items_table.c.id == UUID(second["id"]))
                .values(parent_item_id=UUID(first["id"]))
            )
        assert move(c, first, second).status_code == 409


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_statuses_and_commitments() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        life = make_container(c, name="Life")

        assert (
            c.post(
                items_path,
                headers=headers,
                json={"name": "Pact", "kind": "commitment", "endeavour_id": life["id"]},
            ).status_code
            == 422
        )
        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "Pact",
                    "kind": "commitment",
                    "endeavour_id": life["id"],
                    "times_per_week": 3,
                    "status": "done",
                },
            ).status_code
            == 422
        )
        for target in (0, 8, "3"):
            assert (
                c.post(
                    items_path,
                    headers=headers,
                    json={
                        "name": f"Pact {target}",
                        "kind": "commitment",
                        "endeavour_id": life["id"],
                        "times_per_week": target,
                    },
                ).status_code
                == 422
            )
        pact = make_item(c, life, name="Pact", kind="commitment", times_per_week=3)
        assert pact["times_per_week"] == 3
        assert (
            c.patch(
                f"{items_path}/{pact['id']}",
                headers=headers,
                json={"status": "done"},
            ).status_code
            == 422
        )
        assert (
            c.patch(
                f"{items_path}/{pact['id']}",
                headers=headers,
                json={"times_per_week": None},
            ).status_code
            == 422
        )
        paused = c.patch(
            f"{items_path}/{pact['id']}",
            headers=headers,
            json={"status": "paused"},
        )
        assert paused.status_code == 200 and paused.json()["status"] == "paused"

        task = make_item(c, life, name="Task", kind="task", status="done")
        assert task["completed_at"] is not None
        assert (
            c.post(
                items_path,
                headers=headers,
                json={
                    "name": "Odd",
                    "kind": "task",
                    "endeavour_id": life["id"],
                    "status": "nope",
                },
            ).status_code
            == 422
        )


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_commitment_checkin_and_undo() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        gym = make_item(c, general(c), name="Gym", kind="commitment", times_per_week=3)
        task = make_item(c, general(c), name="Read", kind="task")

        checked = c.post(f"{items_path}/{gym['id']}/checkin", headers=headers, json={})
        assert checked.status_code == 200
        dates = checked.json()["checkin_dates"]
        assert len(dates) == 1 and date.fromisoformat(dates[0]) == london_today()
        assert moment(checked.json()["updated_at"]) >= moment(gym["updated_at"])

        again = c.post(f"{items_path}/{gym['id']}/checkin", headers=headers, json={})
        assert again.status_code == 200
        assert again.json()["checkin_dates"] == dates

        undone = c.request(
            "DELETE", f"{items_path}/{gym['id']}/checkin", headers=headers, json={}
        )
        assert undone.status_code == 200 and undone.json()["checkin_dates"] == []
        assert (
            c.request(
                "DELETE",
                f"{items_path}/{gym['id']}/checkin",
                headers=headers,
                json={},
            ).status_code
            == 200
        )

        assert (
            c.post(
                f"{items_path}/{task['id']}/checkin", headers=headers, json={}
            ).status_code
            == 422
        )
        assert (
            c.request(
                "DELETE",
                f"{items_path}/{task['id']}/checkin",
                headers=headers,
                json={},
            ).status_code
            == 422
        )
        c.patch(f"{items_path}/{gym['id']}", headers=headers, json={"status": "paused"})
        assert (
            c.post(
                f"{items_path}/{gym['id']}/checkin", headers=headers, json={}
            ).status_code
            == 409
        )
        assert (
            c.post(
                f"{items_path}/{uuid4()}/checkin", headers=headers, json={}
            ).status_code
            == 404
        )


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_commitment_weeks_and_streak() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        gym = make_item(c, general(c), name="Gym", kind="commitment", times_per_week=2)
        today = london_today()
        monday = today - timedelta(days=today.weekday())
        with db.begin() as conn:
            conn.execute(
                items_table.update()
                .where(items_table.c.id == UUID(gym["id"]))
                .values(created_at=datetime.now(UTC) - timedelta(days=40))
            )
            for offset in (7, 6, 14, 13):
                conn.execute(
                    checkins_table.insert().values(
                        user_id=owner.OWNER_ID,
                        endeavour_id=UUID(gym["id"]),
                        completed_on=monday - timedelta(days=offset),
                    )
                )

        item = c.get(f"{items_path}/{gym['id']}", headers=headers).json()
        assert item["streak_weeks"] == 2
        assert [week["week_start"] for week in item["recent_weeks"]] == [
            (monday - timedelta(weeks=3)).isoformat(),
            (monday - timedelta(weeks=2)).isoformat(),
            (monday - timedelta(weeks=1)).isoformat(),
            monday.isoformat(),
        ]
        assert item["recent_weeks"][1]["count"] == 2
        assert item["recent_weeks"][1]["met"] is True
        assert item["recent_weeks"][2]["count"] == 2
        assert item["recent_weeks"][2]["met"] is True
        assert item["recent_weeks"][-1]["count"] == 0
        assert item["recent_weeks"][-1]["met"] is False
        assert item["checkin_dates"] == []

        with db.begin() as conn:
            conn.execute(
                checkins_table.delete().where(
                    checkins_table.c.endeavour_id == UUID(gym["id"]),
                    checkins_table.c.completed_on == monday - timedelta(days=14),
                )
            )
        item = c.get(f"{items_path}/{gym['id']}", headers=headers).json()
        assert item["streak_weeks"] == 1

        with db.begin() as conn:
            conn.execute(
                checkins_table.delete().where(
                    checkins_table.c.endeavour_id == UUID(gym["id"]),
                    checkins_table.c.completed_on == monday - timedelta(days=7),
                )
            )
            conn.execute(
                checkins_table.delete().where(
                    checkins_table.c.endeavour_id == UUID(gym["id"]),
                    checkins_table.c.completed_on == monday - timedelta(days=6),
                )
            )
        item = c.get(f"{items_path}/{gym['id']}", headers=headers).json()
        assert item["streak_weeks"] == 0

        c.patch(f"{items_path}/{gym['id']}", headers=headers, json={"status": "paused"})
        item = c.get(f"{items_path}/{gym['id']}", headers=headers).json()
        assert item["streak_weeks"] == 0


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_links() -> None:
    db, token = build()
    foreign = uuid4()
    foreign_item = uuid4()
    add_foreign_container(db, foreign)
    with db.begin() as conn:
        conn.execute(
            items_table.insert().values(
                id=foreign_item,
                user_id=2,
                endeavour_id=foreign,
                kind="task",
                name="Elsewhere",
                sort_order=0,
            )
        )
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        career = make_container(c, name="Career")
        piano = make_item(c, career, name="Piano", kind="task")
        reading = make_item(c, career, name="Reading", kind="task")
        other = make_item(c, general(c), name="Elsewhere", kind="task")

        linked = c.post(
            f"{items_path}/{piano['id']}/links",
            headers=headers,
            json={"target_id": reading["id"]},
        )
        assert linked.status_code == 201
        assert linked.json()["linked_ids"] == [reading["id"]]

        duplicate = c.post(
            f"{items_path}/{piano['id']}/links",
            headers=headers,
            json={"target_id": reading["id"]},
        )
        assert duplicate.status_code in (200, 201)
        assert duplicate.json()["linked_ids"] == [reading["id"]]

        reverse = c.post(
            f"{items_path}/{reading['id']}/links",
            headers=headers,
            json={"target_id": piano["id"]},
        )
        assert reverse.status_code in (200, 201)
        assert reverse.json()["linked_ids"] == [piano["id"]]
        assert c.get(f"{items_path}/{piano['id']}", headers=headers).json()[
            "linked_ids"
        ] == [reading["id"]]

        assert (
            c.post(
                f"{items_path}/{piano['id']}/links",
                headers=headers,
                json={"target_id": piano["id"]},
            ).status_code
            == 422
        )
        assert (
            c.post(
                f"{items_path}/{piano['id']}/links",
                headers=headers,
                json={"target_id": str(uuid4())},
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"{items_path}/{piano['id']}/links",
                headers=headers,
                json={"target_id": str(foreign_item)},
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"{items_path}/{piano['id']}/links",
                headers=headers,
                json={"target_id": other["id"]},
            ).status_code
            == 422
        )
        assert (
            c.post(
                f"{items_path}/{piano['id']}/links",
                headers=headers,
                json={"target_id": reading["id"], "wat": 1},
            ).status_code
            == 422
        )
        assert (
            c.post(
                f"{items_path}/{piano['id']}/links",
                headers=headers,
                json={"target_id": career["id"]},
            ).status_code
            == 404
        )

        removed = c.request(
            "DELETE",
            f"{items_path}/{piano['id']}/links/{reading['id']}",
            headers=headers,
            json={},
        )
        assert removed.status_code == 200 and removed.json()["linked_ids"] == []
        assert (
            c.get(f"{items_path}/{reading['id']}", headers=headers).json()["linked_ids"]
            == []
        )
        assert (
            c.request(
                "DELETE",
                f"{items_path}/{piano['id']}/links/{reading['id']}",
                headers=headers,
                json={},
            ).status_code
            == 200
        )
        assert (
            c.request(
                "DELETE",
                f"{items_path}/{piano['id']}/links/{uuid4()}",
                headers=headers,
                json={},
            ).status_code
            == 404
        )


def test_permanent_delete_cascades() -> None:
    db, token = build()
    with patch.object(database, "engine", return_value=db):
        c = client(db, token)
        life = make_container(c, name="Life")
        make_container(c, name="Other")
        goal = make_item(c, life, name="Goal", kind="goal")
        make_item(c, life, name="Task", kind="task", parent_item_id=goal["id"])
        habit = make_item(
            c,
            life,
            name="Habit",
            kind="commitment",
            parent_item_id=goal["id"],
            times_per_week=3,
        )
        keep = make_item(c, life, name="Keep", kind="task")

        def delete(url: str) -> Any:
            return c.request(
                "DELETE",
                url,
                headers=dict(headers, **{"Content-Type": "application/json"}),
                content="{}",
            )

        c.post(
            f"{items_path}/{goal['id']}/links",
            headers=headers,
            json={"target_id": keep["id"]},
        )
        c.post(f"{items_path}/{habit['id']}/checkin", headers=headers, json={})
        with db.begin() as conn:
            assert conn.scalar(select(func.count()).select_from(links_table)) == 1
            assert conn.scalar(select(func.count()).select_from(checkins_table)) == 1

        deleted = delete(f"{items_path}/{goal['id']}")
        assert deleted.status_code == 204
        names = {row["name"] for row in c.get(items_path, headers=headers).json()}
        assert "Goal" not in names
        assert "Task" not in names
        assert "Habit" not in names
        assert "Keep" in names
        with db.begin() as conn:
            assert conn.scalar(select(func.count()).select_from(links_table)) == 0
            assert conn.scalar(select(func.count()).select_from(checkins_table)) == 0

        assert delete(f"{path}/{life['id']}").status_code == 204
        remaining = c.get(path, headers=headers).json()
        assert {row["name"] for row in remaining} == {"General", "Other"}
        assert delete(f"{path}/{general(c)['id']}").status_code == 409
        assert delete(f"{path}/{uuid4()}").status_code == 404
        assert delete(f"{items_path}/{uuid4()}").status_code == 404
