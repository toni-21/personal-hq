import base64
import hashlib
import os
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from app import database, note_store, owner
from app.main import app

path = "/api/notes"
headers = {"Origin": "http://localhost:3000", "X-HQ-Request": "1"}
ENV = {"HQ_WEB_PORT": "3000", "HQ_VAULT_NAME": "TestVault"}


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
def world(tmp_path: Path) -> Iterator[tuple[TestClient, TestClient, Path]]:
    db, token = build()
    vault = tmp_path / "vault"
    vault.mkdir(parents=True)
    environment = dict(ENV, HQ_NOTES_DIR=str(vault))
    with (
        patch.dict("os.environ", environment),
        patch.object(database, "engine", return_value=db),
    ):
        yield client(db, token), client(db), vault


def note_id(relative: str) -> str:
    return base64.urlsafe_b64encode(relative.encode()).decode().rstrip("=")


def decode(value: str) -> str:
    padded = value + "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(padded).decode()


def write(vault: Path, relative: str, text: str, modified: int) -> Path:
    target = vault / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    os.utime(target, (modified, modified))
    return target


def moment(value: int) -> str:
    return datetime.fromtimestamp(value, UTC).isoformat().replace("+00:00", "Z")


def make_world(owner_client: TestClient) -> tuple[dict[str, str], dict[str, str]]:
    career = owner_client.post(
        "/api/endeavours", json={"name": "Career"}, headers=headers
    ).json()
    goal = owner_client.post(
        "/api/items",
        json={"endeavour_id": career["id"], "kind": "goal", "name": "Growth"},
        headers=headers,
    ).json()
    return career, goal


def test_requires_owner_session(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    owner_client, anonymous, vault = world
    write(vault, "Welcome.md", "# Hello\n\nBody.\n", 1_700_000_000)
    assert anonymous.get(path, headers=headers).status_code == 401
    assert (
        anonymous.get(f"{path}/{note_id('Welcome.md')}", headers=headers).status_code
        == 401
    )
    assert owner_client.get(path, headers=headers).status_code == 200


def test_missing_vault_is_empty(
    world: tuple[TestClient, TestClient, Path], tmp_path: Path
) -> None:
    owner_client, _, _ = world
    missing = tmp_path / "absent"
    with patch.dict("os.environ", HQ_NOTES_DIR=str(missing)):
        listed = owner_client.get(path, headers=headers)
        assert listed.status_code == 200
        assert listed.json() == {
            "vault": "TestVault",
            "writable": False,
            "notes": [],
        }
        assert (
            owner_client.get(
                f"{path}/{note_id('absent.md')}", headers=headers
            ).status_code
            == 404
        )


def test_lists_newest_first_with_metadata(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    owner_client, _, vault = world
    write(
        vault,
        "Welcome.md",
        "---\ntags: [research, idea]\n---\n# Welcome home\n\n"
        "The **first** body line.\n",
        1_700_000_000,
    )
    write(
        vault,
        "folder/Note Two.md",
        "---\ntags: alpha, beta\n---\nPlain excerpt with [a link](https://x).\n",
        1_700_000_100,
    )
    write(
        vault,
        "folder/deep/Third.md",
        "# Third\n\nThird body.\n",
        1_700_000_050,
    )
    write(vault, "image.png", "not a note", 1_700_000_200)

    response = owner_client.get(path, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["vault"] == "TestVault"
    assert body["writable"] is True
    assert [row["path"] for row in body["notes"]] == [
        "folder/Note Two.md",
        "folder/deep/Third.md",
        "Welcome.md",
    ]
    first, second, third = body["notes"]

    assert decode(first["id"]) == "folder/Note Two.md"
    assert first["title"] == "Note Two"
    assert first["excerpt"] == "Plain excerpt with a link."
    assert first["tags"] == ["alpha", "beta"]
    assert first["modified"] == moment(1_700_000_100)
    assert first["modified"].endswith("Z")
    assert first["endeavour"] is None
    assert first["item"] is None

    assert second["title"] == "Third"
    assert second["excerpt"] == "Third body."
    assert second["tags"] == []

    assert third["title"] == "Welcome home"
    assert third["excerpt"] == "The first body line."
    assert third["tags"] == ["research", "idea"]


def test_hidden_files_and_outside_symlinks_skipped(
    world: tuple[TestClient, TestClient, Path], tmp_path: Path
) -> None:
    owner_client, _, vault = world
    write(vault, "Visible.md", "# Visible\n\nShown.\n", 1_700_000_000)
    write(vault, ".secret.md", "# Secret\n\nHidden.\n", 1_700_000_010)
    write(vault, ".obsidian/app.md", "# Config\n\nHidden.\n", 1_700_000_020)
    write(vault, "folder/.draft.md", "# Draft\n\nHidden.\n", 1_700_000_030)
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n\nNot yours.\n", encoding="utf-8")
    (vault / "escape.md").symlink_to(outside)
    (vault / "escape").mkdir()
    (vault / "escape/nested.md").symlink_to(outside)

    listed = owner_client.get(path, headers=headers).json()["notes"]
    assert [row["path"] for row in listed] == ["Visible.md"]
    for relative in ("escape.md", "escape/nested.md", ".secret.md"):
        response = owner_client.get(f"{path}/{note_id(relative)}", headers=headers)
        assert response.status_code == 404


def test_title_excerpt_and_tags(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    owner_client, _, vault = world
    write(
        vault,
        "folder/plain.md",
        "---\ntags: [ \"one\", 'two' ]\n---\n> **Bold** [link](https://x) and "
        "`code` here\n",
        1_700_000_000,
    )
    write(
        vault,
        "Long.md",
        "# A title #\n\n" + ("word " * 60) + "\n",
        1_700_000_010,
    )
    write(
        vault,
        "Fallback.md",
        "No heading, just prose.\n",
        1_700_000_020,
    )
    write(
        vault,
        "Nested/Deeply Named.md",
        "---\ntags: solo\n---\nBody after frontmatter.\n",
        1_700_000_030,
    )

    rows = {
        row["path"]: row
        for row in owner_client.get(path, headers=headers).json()["notes"]
    }

    plain = rows["folder/plain.md"]
    assert plain["title"] == "plain"
    assert plain["excerpt"] == "Bold link and code here"
    assert plain["tags"] == ["one", "two"]

    long = rows["Long.md"]
    assert long["title"] == "A title"
    assert 170 < len(long["excerpt"]) <= 180

    fallback = rows["Fallback.md"]
    assert fallback["title"] == "Fallback"
    assert fallback["excerpt"] == "No heading, just prose."

    nested = rows["Nested/Deeply Named.md"]
    assert nested["title"] == "Deeply Named"
    assert nested["excerpt"] == "Body after frontmatter."
    assert nested["tags"] == ["solo"]


def test_detail_returns_content(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    owner_client, _, vault = world
    text = "---\ntags: [a, b]\n---\n# Detail\n\nFull body.\n"
    write(vault, "folder/Detail.md", text, 1_700_000_000)

    listed = owner_client.get(path, headers=headers).json()["notes"][0]
    response = owner_client.get(f"{path}/{listed['id']}", headers=headers)
    assert response.status_code == 200
    assert response.json() == {
        "id": listed["id"],
        "path": "folder/Detail.md",
        "title": "Detail",
        "excerpt": "Full body.",
        "content": text,
        "body": "Full body.",
        "modified": moment(1_700_000_000),
        "tags": ["a", "b"],
        "endeavour": None,
        "item": None,
        "etag": hashlib.sha256(text.encode()).hexdigest(),
    }
    absent = owner_client.get(f"{path}/{note_id('folder/Absent.md')}", headers=headers)
    assert absent.status_code == 404


def test_invalid_ids(world: tuple[TestClient, TestClient, Path]) -> None:
    owner_client, _, vault = world
    write(vault, "Note.md", "# Note\n", 1_700_000_000)
    for invalid in (
        "not base64!",
        "a",
        base64.urlsafe_b64encode(b"\xff\xfe").decode().rstrip("="),
        note_id("Note.txt"),
    ):
        response = owner_client.get(f"{path}/{invalid}", headers=headers)
        assert response.status_code == 404


def test_traversal_and_absolute_paths(
    world: tuple[TestClient, TestClient, Path], tmp_path: Path
) -> None:
    owner_client, _, vault = world
    write(vault, "Note.md", "# Note\n", 1_700_000_000)
    (tmp_path / "outside.md").write_text("# Outside\n", encoding="utf-8")
    for invalid in ("../outside.md", "../../etc/passwd", "/etc/passwd"):
        response = owner_client.get(f"{path}/{note_id(invalid)}", headers=headers)
        assert response.status_code == 404


def test_links_filters_and_broken_parent(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, goal = make_world(client)
    write(
        vault,
        "linked.md",
        f"---\nendeavour_id: {career['id']}\nitem_id: {goal['id']}\n---\n"
        "# Linked\n\nBody\n",
        1,
    )
    write(
        vault,
        "direct.md",
        f"---\nendeavour_id: {career['id']}\n---\n# Direct\n",
        2,
    )
    write(
        vault,
        "broken.md",
        f"---\nendeavour_id: {career['id']}\n"
        "item_id: 00000000-0000-0000-0000-000000000000\n---\n# Broken\n",
        3,
    )
    listed = client.get(path, headers=headers).json()
    by_path = {row["path"]: row for row in listed["notes"]}
    assert listed["writable"] is True
    assert by_path["linked.md"]["item"]["name"] == "Growth"
    assert by_path["linked.md"]["item"]["kind"] == "item"
    assert by_path["linked.md"]["item"]["missing"] is False
    assert by_path["linked.md"]["endeavour"]["name"] == "Career"
    assert by_path["linked.md"]["endeavour"]["kind"] == "endeavour"
    assert by_path["broken.md"]["item"]["missing"] is True
    assert by_path["broken.md"]["item"]["name"] == ""
    assert by_path["linked.md"]["endeavour"]["id"] == career["id"]

    direct = client.get(f"{path}?endeavour_id={career['id']}", headers=headers).json()
    assert [row["path"] for row in direct["notes"]] == ["broken.md", "direct.md"]
    rolled = client.get(
        f"{path}?endeavour_id={career['id']}&rollup=true", headers=headers
    ).json()
    assert [row["path"] for row in rolled["notes"]] == [
        "broken.md",
        "direct.md",
        "linked.md",
    ]


def test_quoted_frontmatter_links_resolve(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, goal = make_world(client)
    for relative, quote, modified in (
        ("double.md", '"', 1),
        ("single.md", "'", 2),
        ("plain.md", "", 3),
    ):
        write(
            vault,
            relative,
            f"---\nendeavour_id: {quote}{career['id']}{quote}\n"
            f"item_id: {quote}{goal['id']}{quote}\n---\n# Quoted\n",
            modified,
        )
    by_path = {
        row["path"]: row for row in client.get(path, headers=headers).json()["notes"]
    }
    for relative in ("double.md", "single.md", "plain.md"):
        assert by_path[relative]["endeavour"]["id"] == career["id"]
        assert by_path[relative]["item"]["id"] == goal["id"]


def test_fenced_code_is_not_a_heading(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    write(
        vault,
        "fenced.md",
        "```sh\n# install\nmake install\n```\n\n# Real title\n\nBody.\n",
        1,
    )
    snippet = "```sh\n# install\nmake install\n```\n"
    write(vault, "comment.md", snippet, 2)
    by_path = {
        row["path"]: row for row in client.get(path, headers=headers).json()["notes"]
    }
    assert by_path["fenced.md"]["title"] == "Real title"
    assert by_path["comment.md"]["title"] == "comment"

    detail = client.get(f"{path}/{by_path['comment.md']['id']}", headers=headers).json()
    saved = client.patch(
        f"{path}/{by_path['comment.md']['id']}",
        headers=headers,
        json={"tags": ["x"], "expected_etag": detail["etag"]},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["title"] == "comment"
    assert snippet in (vault / "comment.md").read_text()


def test_item_filter_returns_only_item_notes(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, goal = make_world(client)
    write(
        vault,
        "linked.md",
        f"---\nendeavour_id: {career['id']}\nitem_id: {goal['id']}\n---\n# Linked\n",
        1,
    )
    write(
        vault,
        "direct.md",
        f"---\nendeavour_id: {career['id']}\n---\n# Direct\n",
        2,
    )
    listed = client.get(f"{path}?item_id={goal['id']}", headers=headers).json()
    assert [row["path"] for row in listed["notes"]] == ["linked.md"]


def test_rollup_respects_archived_items(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, goal = make_world(client)
    write(
        vault,
        "linked.md",
        f"---\nendeavour_id: {career['id']}\nitem_id: {goal['id']}\n---\n# Linked\n",
        1,
    )
    client.post(f"/api/items/{goal['id']}/archive", json={}, headers=headers)
    rolled = client.get(
        f"{path}?endeavour_id={career['id']}&rollup=true", headers=headers
    ).json()
    assert [row["path"] for row in rolled["notes"]] == []
    archived = client.get(
        f"{path}?endeavour_id={career['id']}&rollup=true&include_archived=true",
        headers=headers,
    ).json()
    assert [row["path"] for row in archived["notes"]] == ["linked.md"]


def test_detail_links_body_and_etag(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, goal = make_world(client)
    text = (
        f"---\nendeavour_id: {career['id']}\nitem_id: {goal['id']}\n---\n"
        "# Detail\n\nFull body.\n"
    )
    write(vault, "Detail.md", text, 1_700_000_000)
    listed = client.get(path, headers=headers).json()["notes"][0]
    detail = client.get(f"{path}/{listed['id']}", headers=headers).json()
    assert detail["body"] == "Full body."
    assert detail["etag"] == hashlib.sha256(text.encode()).hexdigest()
    assert detail["endeavour"]["name"] == "Career"
    assert detail["item"]["name"] == "Growth"


def test_create_edit_and_conflict(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, _ = make_world(client)
    created = client.post(
        path,
        headers=headers,
        json={
            "title": "First note",
            "body": "One",
            "tags": ["a"],
            "endeavour_id": career["id"],
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["path"].startswith("Personal HQ/")
    assert body["tags"] == ["a"]
    assert body["body"] == "One"
    text = (vault / body["path"]).read_text()
    assert "endeavour_id:" in text
    assert "created_at:" in text

    edited = client.patch(
        f"{path}/{body['id']}",
        headers=headers,
        json={
            "title": "Renamed",
            "body": "Two",
            "expected_etag": body["etag"],
        },
    )
    assert edited.status_code == 200
    assert edited.json()["title"] == "Renamed"
    assert edited.json()["body"] == "Two"
    assert edited.json()["etag"] != body["etag"]
    assert "# Renamed" in (vault / body["path"]).read_text()

    stale = client.patch(
        f"{path}/{body['id']}",
        headers=headers,
        json={"body": "Stale", "expected_etag": body["etag"]},
    )
    assert stale.status_code == 409
    assert "Two" in (vault / body["path"]).read_text()


def test_create_same_title_gets_distinct_paths(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    first = client.post(path, headers=headers, json={"title": "Same title"}).json()
    second = client.post(path, headers=headers, json={"title": "Same title"}).json()
    assert first["path"] != second["path"]
    assert first["path"] == "Personal HQ/same-title.md"
    assert second["path"] == "Personal HQ/same-title-2.md"
    assert (vault / first["path"]).is_file()
    assert (vault / second["path"]).is_file()


def test_create_with_item_derives_endeavour(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, goal = make_world(client)
    created = client.post(
        path,
        headers=headers,
        json={"title": "Item note", "item_id": goal["id"]},
    )
    assert created.status_code == 201
    detail = created.json()
    assert detail["item"]["id"] == goal["id"]
    assert detail["endeavour"]["id"] == career["id"]
    text = (vault / detail["path"]).read_text()
    assert f"endeavour_id: {career['id']}" in text
    assert f"item_id: {goal['id']}" in text


def test_create_rejects_unknown_links(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, _ = world
    missing = "00000000-0000-0000-0000-000000000000"
    unknown_item = client.post(
        path, headers=headers, json={"title": "Bad item", "item_id": missing}
    )
    assert unknown_item.status_code == 404
    unknown_endeavour = client.post(
        path,
        headers=headers,
        json={"title": "Bad endeavour", "endeavour_id": missing},
    )
    assert unknown_endeavour.status_code == 404


def test_attach_detach_matrix(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, goal = make_world(client)
    other = client.post(
        "/api/endeavours", json={"name": "Health"}, headers=headers
    ).json()
    created = client.post(path, headers=headers, json={"title": "Matrix"}).json()
    current = created

    attached = client.patch(
        f"{path}/{current['id']}",
        headers=headers,
        json={"item_id": goal["id"], "expected_etag": current["etag"]},
    )
    assert attached.status_code == 200
    current = attached.json()
    assert current["item"]["id"] == goal["id"]
    assert current["endeavour"]["id"] == career["id"]
    text = (vault / current["path"]).read_text()
    assert f"endeavour_id: {career['id']}" in text
    assert f"item_id: {goal['id']}" in text

    detach_item = client.patch(
        f"{path}/{current['id']}",
        headers=headers,
        json={"item_id": None, "expected_etag": current["etag"]},
    )
    assert detach_item.status_code == 200
    current = detach_item.json()
    assert current["item"] is None
    assert current["endeavour"]["id"] == career["id"]

    unlinked = client.patch(
        f"{path}/{current['id']}",
        headers=headers,
        json={
            "endeavour_id": None,
            "item_id": None,
            "expected_etag": current["etag"],
        },
    )
    assert unlinked.status_code == 200
    current = unlinked.json()
    assert current["item"] is None
    assert current["endeavour"] is None

    reattached = client.patch(
        f"{path}/{current['id']}",
        headers=headers,
        json={"item_id": goal["id"], "expected_etag": current["etag"]},
    )
    assert reattached.status_code == 200
    current = reattached.json()

    conflict = client.patch(
        f"{path}/{current['id']}",
        headers=headers,
        json={
            "endeavour_id": other["id"],
            "item_id": goal["id"],
            "expected_etag": current["etag"],
        },
    )
    assert conflict.status_code == 422
    assert f"item_id: {goal['id']}" in (vault / current["path"]).read_text()


def test_ordinary_edit_preserves_broken_links_and_unknown_keys(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    career, _ = make_world(client)
    broken = "00000000-0000-0000-0000-000000000000"
    write(
        vault,
        "Broken.md",
        f"---\naliases: [x]\nendeavour_id: {career['id']}\n"
        f"item_id: {broken}\ncreated_at: yesterday\n---\n# Broken\n\nOld body\n",
        1,
    )
    listed = client.get(path, headers=headers).json()["notes"][0]
    detail = client.get(f"{path}/{listed['id']}", headers=headers).json()
    edited = client.patch(
        f"{path}/{listed['id']}",
        headers=headers,
        json={"tags": ["new"], "expected_etag": detail["etag"]},
    )
    assert edited.status_code == 200
    text = (vault / "Broken.md").read_text()
    assert "aliases: [x]" in text
    assert f"item_id: {broken}" in text
    assert f"endeavour_id: {career['id']}" in text
    assert "created_at: yesterday" in text
    assert "tags: [new]" in text
    detail = edited.json()
    assert detail["item"]["missing"] is True
    assert detail["tags"] == ["new"]


def test_write_requires_writable_vault(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    created = client.post(path, headers=headers, json={"title": "Existing"}).json()
    with patch.object(note_store, "writable", return_value=False):
        blocked_create = client.post(path, headers=headers, json={"title": "Blocked"})
        assert blocked_create.status_code == 503

        blocked_update = client.patch(
            f"{path}/{created['id']}",
            headers=headers,
            json={"body": "Nope", "expected_etag": created["etag"]},
        )
        assert blocked_update.status_code == 503
    assert not (vault / "Personal HQ/blocked.md").exists()


def test_write_rejects_unsafe_paths(
    world: tuple[TestClient, TestClient, Path], tmp_path: Path
) -> None:
    client, _, vault = world
    created = client.post(path, headers=headers, json={"title": "Safe"}).json()
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n", encoding="utf-8")
    (vault / "escape.md").symlink_to(outside)
    real = vault / "real.md"
    real.write_text("# Real\n\nBody\n", encoding="utf-8")
    (vault / "alias.md").symlink_to(real)
    for relative in ("../outside.md", "/etc/passwd", "escape.md", "alias.md"):
        response = client.patch(
            f"{path}/{note_id(relative)}",
            headers=headers,
            json={"body": "Hack", "expected_etag": created["etag"]},
        )
        assert response.status_code == 404
    assert outside.read_text() == "# Outside\n"
    assert real.read_text() == "# Real\n\nBody\n"


def test_preamble_survives_edits_and_noop_does_not_rewrite(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, vault = world
    text = (
        "---\ntags: [old]\n---\nIntro paragraph above the title.\n\n"
        "# Heading\n\nBody.\n\n"
    )
    write(vault, "Intro.md", text, 1)
    detail = client.get(f"{path}/{note_id('Intro.md')}", headers=headers).json()

    noop = client.patch(
        f"{path}/{detail['id']}",
        headers=headers,
        json={"expected_etag": detail["etag"]},
    )
    assert noop.status_code == 200
    assert (vault / "Intro.md").read_text() == text

    tagged = client.patch(
        f"{path}/{detail['id']}",
        headers=headers,
        json={"tags": ["new"], "expected_etag": detail["etag"]},
    )
    assert tagged.status_code == 200
    edited = (vault / "Intro.md").read_text()
    assert "Intro paragraph above the title." in edited
    assert edited.index("Intro paragraph above the title.") < edited.index("# Heading")
    assert "tags: [new]" in edited

    renamed = client.patch(
        f"{path}/{detail['id']}",
        headers=headers,
        json={"title": "Renamed", "expected_etag": tagged.json()["etag"]},
    )
    assert renamed.status_code == 200
    edited = (vault / "Intro.md").read_text()
    assert "Intro paragraph above the title." in edited
    assert edited.index("Intro paragraph above the title.") < edited.index("# Renamed")


def test_create_rejects_symlinked_folder(
    world: tuple[TestClient, TestClient, Path], tmp_path: Path
) -> None:
    client, _, vault = world
    outside = tmp_path / "outside"
    outside.mkdir()
    (vault / "Personal HQ").symlink_to(outside)
    response = client.post(path, headers=headers, json={"title": "Escape"})
    assert response.status_code == 404
    assert list(outside.iterdir()) == []


def test_create_and_update_reject_unsafe_tags(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, _ = world
    for bad in ("a\nb", "a[b", "a]b", "a,b", "a:b"):
        created = client.post(
            path, headers=headers, json={"title": "Tags", "tags": [bad]}
        )
        assert created.status_code == 422
    valid = client.post(
        path, headers=headers, json={"title": "Tags", "tags": ["fine"]}
    ).json()
    patched = client.patch(
        f"{path}/{valid['id']}",
        headers=headers,
        json={"tags": ["a:b"], "expected_etag": valid["etag"]},
    )
    assert patched.status_code == 422


def test_write_limits(
    world: tuple[TestClient, TestClient, Path],
) -> None:
    client, _, _ = world
    blank = client.post(path, headers=headers, json={"title": "   "})
    assert blank.status_code == 422
    too_long = client.post(path, headers=headers, json={"title": "x" * 121})
    assert too_long.status_code == 422
    oversized = client.post(
        path,
        headers=headers,
        json={"title": "Too big", "body": "x" * (256 * 1024 + 1)},
    )
    assert oversized.status_code == 422

    created = client.post(path, headers=headers, json={"title": "Sized"}).json()
    oversized_patch = client.patch(
        f"{path}/{created['id']}",
        headers=headers,
        json={
            "body": "x" * (256 * 1024 + 1),
            "expected_etag": created["etag"],
        },
    )
    assert oversized_patch.status_code == 422
