"""Scoped AI access: read tools, validated writes, focus and audit."""

import json
import os
import secrets
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Connection,
    DateTime,
    Integer,
    RowMapping,
    String,
    Table,
    Text,
    Uuid,
    func,
    select,
)

from app import auth, database, note_store
from app.endeavours import (
    Container,
    ContainerCreate,
    ContainerUpdate,
    Item,
    ItemCreate,
    ItemMove,
    ItemUpdate,
    LinkCreate,
    UuidValue,
    _same_container_name,
    checkins,
    container_present,
    endeavour_items,
    endeavours,
    ensure_general,
    is_descendant,
    item_present,
    links,
    local_today,
    next_container_order,
    next_item_order,
    owned_container,
    owned_item,
    pair,
    sibling_clash,
    validate_item,
    validate_parent,
    zone_of,
)
from app.owner import OWNER_ID, metadata

path = "/api/ai"
router = APIRouter(prefix=path)

stamp = DateTime(timezone=True)
FocusType = Literal["endeavour", "item"]

ai_audit = Table(
    "ai_audit",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("user_id", Integer, nullable=False, default=OWNER_ID),
    Column("tool", String(64), nullable=False),
    Column("node_type", String(16)),
    Column("node_id", Uuid),
    Column("request", JSON, nullable=False, default=dict),
    Column("result_summary", Text, nullable=False, default=""),
    Column("success", Boolean, nullable=False, default=True),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)

ai_focus = Table(
    "ai_focus",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, nullable=False, default=OWNER_ID),
    Column("node_type", String(16), nullable=False),
    Column("node_id", Uuid, nullable=False),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FocusSet(Strict):
    node_type: FocusType
    node_id: UuidValue


class Crumb(BaseModel):
    node_type: FocusType
    node_id: UUID
    name: str


class Focused(BaseModel):
    node_type: FocusType
    node_id: UUID
    name: str
    container: Container
    item: Item | None
    breadcrumb: list[Crumb]
    notes: list[note_store.NoteSummary]


class ContainerTree(Container):
    items: list[Item]


class Tree(BaseModel):
    endeavours: list[ContainerTree]


class Search(BaseModel):
    endeavours: list[Container]
    items: list[Item]


class DueTask(BaseModel):
    item: Item
    container: Container
    breadcrumb: list[Crumb]


class Due(BaseModel):
    tasks: list[DueTask]


class WeekCommitment(BaseModel):
    item: Item
    container: Container
    breadcrumb: list[Crumb]
    this_week: int
    target: int


class WeekBoard(BaseModel):
    commitments: list[WeekCommitment]


class ItemDetail(BaseModel):
    item: Item
    container: Container
    parent: Item | None
    children: list[Item]
    breadcrumb: list[Crumb]


class Usage(BaseModel):
    configured: bool
    budget_gbp: float | None = None
    spent_gbp: float | None = None
    remaining_gbp: float | None = None
    percent: float | None = None
    warning: Literal["50", "75", "90", "over"] | None = None
    limit_usd: float | None = None
    spent_usd: float | None = None
    remaining_usd: float | None = None
    limit_reset: str | None = None
    resets_at: str | None = None
    stale: bool = False


USAGE_URL = "https://openrouter.ai/api/v1/key"
_usage_cache: Usage | None = None
_usage_cached_at: datetime | None = None
USAGE_TTL = timedelta(minutes=5)
USAGE_STALE = timedelta(hours=1)


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, ""))
    except ValueError:
        return default
    return value if value > 0 else default


def _usage() -> Usage:
    global _usage_cache, _usage_cached_at
    key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not key:
        return Usage(configured=False)
    now = datetime.now(UTC)
    if (
        _usage_cache is not None
        and _usage_cached_at is not None
        and now - _usage_cached_at < USAGE_TTL
    ):
        return _usage_cache
    budget = _env_float("HQ_AI_MONTHLY_BUDGET_GBP", 5.0)
    rate = _env_float("HQ_GBP_USD_RATE", 1.27)
    try:
        upstream = urllib.request.Request(
            USAGE_URL, headers={"Authorization": f"Bearer {key}"}
        )
        with urllib.request.urlopen(upstream, timeout=5) as response:
            data = json.load(response)["data"]
        if not isinstance(data, dict):
            raise TypeError
        spent_usd = float(data.get("usage_monthly") or 0)
        limit = data.get("limit")
        remaining = data.get("limit_remaining")
        limit_usd = float(limit) if limit is not None else None
        remaining_usd = float(remaining) if remaining is not None else None
        effective = data.get("effective_budget")
        resets_at = effective.get("resets_at") if isinstance(effective, dict) else None
        limit_reset = data.get("limit_reset")
        if not isinstance(limit_reset, str):
            limit_reset = None
        if not isinstance(resets_at, str):
            resets_at = None
    except (urllib.error.URLError, OSError, KeyError, TypeError, ValueError):
        if (
            _usage_cache is not None
            and _usage_cached_at is not None
            and now - _usage_cached_at < USAGE_STALE
        ):
            return _usage_cache.model_copy(update={"stale": True})
        raise HTTPException(503, "AI usage is unavailable.") from None
    spent_gbp = round(spent_usd / rate, 2)
    percent = round(spent_gbp / budget * 100, 1)
    warning: Literal["50", "75", "90", "over"] | None = None
    if percent >= 100:
        warning = "over"
    elif percent >= 90:
        warning = "90"
    elif percent >= 75:
        warning = "75"
    elif percent >= 50:
        warning = "50"
    result = Usage(
        configured=True,
        budget_gbp=round(budget, 2),
        spent_gbp=spent_gbp,
        remaining_gbp=round(budget - spent_gbp, 2),
        percent=percent,
        warning=warning,
        limit_usd=limit_usd,
        spent_usd=round(spent_usd, 2),
        remaining_usd=remaining_usd,
        limit_reset=limit_reset,
        resets_at=resets_at,
    )
    _usage_cache = result
    _usage_cached_at = now
    return result


def _configured_token() -> str:
    return os.getenv("HQ_AI_TOKEN", "").strip()


def _has_token(request: Request) -> bool:
    expected = _configured_token()
    header = request.headers.get("authorization", "")
    prefix = "Bearer "
    if not expected or not header.startswith(prefix):
        return False
    supplied = header[len(prefix) :]
    return secrets.compare_digest(supplied.encode(), expected.encode())


def require_ai(request: Request) -> None:
    if not _has_token(request):
        raise HTTPException(401, "AI access denied.")


def _owner_or_ai(request: Request, conn: Connection) -> None:
    if _has_token(request):
        return
    auth.require(request, conn)


Authorised = Annotated[None, Depends(require_ai)]


def _audit(
    tool: str,
    node_type: str | None,
    node_id: UUID | None,
    payload: dict[str, Any],
    summary: str,
    success: bool,
) -> None:
    with database.engine().begin() as conn:
        conn.execute(
            ai_audit.insert().values(
                user_id=OWNER_ID,
                tool=tool,
                node_type=node_type,
                node_id=node_id,
                request=payload,
                result_summary=summary[:300],
                success=success,
                created_at=datetime.now(UTC),
            )
        )


def _perform[T](
    tool: str,
    node_type: str | None,
    node_id: UUID | None,
    payload: dict[str, Any],
    operation: Callable[[Connection], tuple[T, str, UUID | None]],
) -> T:
    """Run one write and record its outcome, including refusals."""
    success = False
    summary = ""
    final_id = node_id
    try:
        with database.engine().begin() as conn:
            value, summary, final_id = operation(conn)
        success = True
        return value
    except HTTPException as exc:
        summary = f"{exc.status_code}: {exc.detail}"
        raise
    finally:
        _audit(tool, node_type, final_id, payload, summary, success)


def _note_write(
    tool: str,
    operation: Callable[[Connection], tuple[note_store.NoteDetail, str]],
) -> note_store.NoteDetail:
    """Run one note write and audit its path, title and byte count, never its body."""
    success = False
    summary = ""
    payload: dict[str, Any] = {}
    try:
        with database.engine().begin() as conn:
            note, summary = operation(conn)
        payload = {
            "path": note.path,
            "title": note.title,
            "bytes": len(note.body.encode()),
        }
        success = True
        return note
    except HTTPException as exc:
        summary = f"{exc.status_code}: {exc.detail}"
        raise
    except OSError:
        summary = "503: The notes vault could not be written."
        raise HTTPException(503, "The notes vault could not be written.") from None
    finally:
        _audit(tool, "note", None, payload, summary, success)


def _note_writable() -> None:
    if not note_store.writable():
        raise HTTPException(503, "The notes vault is not writable.")


def _note_matches(summary: note_store.NoteSummary, needle: str) -> bool:
    fields = [summary.title, summary.excerpt, summary.path, *summary.tags]
    return any(needle in field.lower() for field in fields)


def _crumbs(
    conn: Connection, container: RowMapping, item: RowMapping | None
) -> list[Crumb]:
    crumbs = [
        Crumb(
            node_type="endeavour",
            node_id=container["id"],
            name=container["name"],
        )
    ]
    chain: list[Crumb] = []
    current = item
    seen: set[UUID] = set()
    while current is not None and current["id"] not in seen and len(chain) < 100:
        seen.add(current["id"])
        chain.append(
            Crumb(
                node_type="item",
                node_id=current["id"],
                name=current["name"],
            )
        )
        parent = current["parent_item_id"]
        current = owned_item(conn, parent) if parent is not None else None
    return crumbs + list(reversed(chain))


def _container_cache(
    conn: Connection, cache: dict[UUID, Container], container_id: UUID
) -> Container:
    if container_id not in cache:
        row = owned_container(conn, container_id)
        cache[container_id] = container_present(conn, row, local_today(zone_of(conn)))
    return cache[container_id]


def _focused(conn: Connection) -> Focused | None:
    row = (
        conn.execute(select(ai_focus).where(ai_focus.c.id == 1))
        .mappings()
        .one_or_none()
    )
    if not row:
        return None
    zone = zone_of(conn)
    if row["node_type"] == "endeavour":
        container_row = owned_container(conn, row["node_id"])
        return Focused(
            node_type="endeavour",
            node_id=container_row["id"],
            name=container_row["name"],
            container=container_present(conn, container_row, local_today(zone)),
            item=None,
            breadcrumb=_crumbs(conn, container_row, None),
            notes=note_store.list_notes(conn, endeavour_id=row["node_id"], rollup=True),
        )
    item_row = owned_item(conn, row["node_id"])
    container_row = owned_container(conn, item_row["endeavour_id"])
    return Focused(
        node_type="item",
        node_id=item_row["id"],
        name=item_row["name"],
        container=container_present(conn, container_row, local_today(zone)),
        item=item_present(conn, item_row, zone),
        breadcrumb=_crumbs(conn, container_row, item_row),
        notes=note_store.list_notes(conn, item_id=row["node_id"]),
    )


@router.get("/usage")
def usage(request: Request) -> Usage:
    with database.engine().begin() as conn:
        auth.require(request, conn)
    return _usage()


@router.get("/chat-link")
def chat_link(request: Request) -> dict[str, str | None]:
    """The most recently read Open WebUI chat, for the pop-out button."""
    with database.engine().begin() as conn:
        _owner_or_ai(request, conn)
    base = os.getenv("OPEN_WEBUI_URL", "http://open-webui:8080").rstrip("/")
    token = os.getenv("OPEN_WEBUI_API_KEY", "")
    if not token:
        return {"chat_id": None}
    try:
        upstream = urllib.request.Request(
            f"{base}/api/v1/chats/?page=1",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(upstream, timeout=5) as response:
            chats = json.load(response)
        if not isinstance(chats, list) or not chats:
            return {"chat_id": None}
        latest = max(
            chats,
            key=lambda chat: (
                chat.get("last_read_at") or 0,
                chat.get("updated_at") or 0,
            ),
        )
        return {"chat_id": latest.get("id")}
    except (urllib.error.URLError, OSError, ValueError):
        return {"chat_id": None}


@router.get("/focus")
def read_focus(_: Authorised) -> Focused | None:
    with database.engine().begin() as conn:
        return _focused(conn)


@router.post("/focus")
def set_focus(request: Request, data: FocusSet) -> Focused | None:
    with database.engine().begin() as conn:
        _owner_or_ai(request, conn)
        if data.node_type == "endeavour":
            owned_container(conn, data.node_id)
        else:
            owned_item(conn, data.node_id)
        now = datetime.now(UTC)
        updated = conn.execute(
            ai_focus.update()
            .where(ai_focus.c.id == 1)
            .values(
                user_id=OWNER_ID,
                node_type=data.node_type,
                node_id=data.node_id,
                updated_at=now,
            )
        ).rowcount
        if not updated:
            conn.execute(
                ai_focus.insert().values(
                    id=1,
                    user_id=OWNER_ID,
                    node_type=data.node_type,
                    node_id=data.node_id,
                    updated_at=now,
                )
            )
        return _focused(conn)


@router.delete("/focus")
def clear_focus(request: Request) -> dict[str, bool]:
    with database.engine().begin() as conn:
        _owner_or_ai(request, conn)
        conn.execute(ai_focus.delete().where(ai_focus.c.id == 1))
    return {"cleared": True}


@router.get("/tree")
def tree(_: Authorised) -> Tree:
    with database.engine().begin() as conn:
        ensure_general(conn)
        zone = zone_of(conn)
        today = local_today(zone)
        containers = (
            conn.execute(
                select(endeavours)
                .where(endeavours.c.user_id == OWNER_ID)
                .order_by(
                    endeavours.c.is_general.desc(),
                    endeavours.c.sort_order,
                    func.lower(endeavours.c.name),
                )
            )
            .mappings()
            .all()
        )
        items = (
            conn.execute(
                select(endeavour_items)
                .where(endeavour_items.c.user_id == OWNER_ID)
                .order_by(
                    endeavour_items.c.endeavour_id,
                    endeavour_items.c.sort_order,
                    func.lower(endeavour_items.c.name),
                )
            )
            .mappings()
            .all()
        )
        grouped: dict[UUID, list[Item]] = {}
        for row in items:
            grouped.setdefault(row["endeavour_id"], []).append(
                item_present(conn, row, zone)
            )
        return Tree(
            endeavours=[
                ContainerTree(
                    **container_present(conn, row, today).model_dump(),
                    items=grouped.get(row["id"], []),
                )
                for row in containers
            ]
        )


@router.get("/endeavours/{endeavour_id}")
def read_endeavour(endeavour_id: UUID, _: Authorised) -> ContainerTree:
    with database.engine().begin() as conn:
        row = owned_container(conn, endeavour_id)
        zone = zone_of(conn)
        items = (
            conn.execute(
                select(endeavour_items)
                .where(
                    endeavour_items.c.user_id == OWNER_ID,
                    endeavour_items.c.endeavour_id == endeavour_id,
                )
                .order_by(
                    endeavour_items.c.sort_order,
                    func.lower(endeavour_items.c.name),
                )
            )
            .mappings()
            .all()
        )
        container = container_present(conn, row, local_today(zone))
        return ContainerTree(
            **container.model_dump(),
            items=[item_present(conn, item, zone) for item in items],
        )


@router.get("/items/{item_id}")
def read_item(item_id: UUID, _: Authorised) -> ItemDetail:
    with database.engine().begin() as conn:
        row = owned_item(conn, item_id)
        zone = zone_of(conn)
        container_row = owned_container(conn, row["endeavour_id"])
        parent = (
            owned_item(conn, row["parent_item_id"])
            if row["parent_item_id"] is not None
            else None
        )
        children = (
            conn.execute(
                select(endeavour_items)
                .where(
                    endeavour_items.c.user_id == OWNER_ID,
                    endeavour_items.c.parent_item_id == item_id,
                )
                .order_by(
                    endeavour_items.c.sort_order,
                    func.lower(endeavour_items.c.name),
                )
            )
            .mappings()
            .all()
        )
        return ItemDetail(
            item=item_present(conn, row, zone),
            container=container_present(conn, container_row, local_today(zone)),
            parent=item_present(conn, parent, zone) if parent else None,
            children=[item_present(conn, child, zone) for child in children],
            breadcrumb=_crumbs(conn, container_row, row),
        )


@router.get("/search")
def search(
    _: Authorised,
    q: Annotated[str, Query(min_length=1, max_length=80)],
) -> Search:
    with database.engine().begin() as conn:
        ensure_general(conn)
        zone = zone_of(conn)
        today = local_today(zone)
        needle = q.strip().lower()
        containers = (
            conn.execute(
                select(endeavours)
                .where(
                    endeavours.c.user_id == OWNER_ID,
                    endeavours.c.archived_at.is_(None),
                    func.lower(endeavours.c.name).contains(needle),
                )
                .order_by(
                    endeavours.c.is_general.desc(),
                    endeavours.c.sort_order,
                    func.lower(endeavours.c.name),
                )
            )
            .mappings()
            .all()
        )
        items = (
            conn.execute(
                select(endeavour_items)
                .where(
                    endeavour_items.c.user_id == OWNER_ID,
                    endeavour_items.c.archived_at.is_(None),
                    func.lower(endeavour_items.c.name).contains(needle),
                )
                .order_by(
                    endeavour_items.c.endeavour_id,
                    endeavour_items.c.sort_order,
                    func.lower(endeavour_items.c.name),
                )
            )
            .mappings()
            .all()
        )
        return Search(
            endeavours=[container_present(conn, row, today) for row in containers],
            items=[item_present(conn, row, zone) for row in items],
        )


@router.get("/due")
def due(_: Authorised) -> Due:
    with database.engine().begin() as conn:
        zone = zone_of(conn)
        tomorrow = datetime.combine(
            local_today(zone) + timedelta(days=1), time.min, tzinfo=zone
        ).astimezone(UTC)
        rows = (
            conn.execute(
                select(endeavour_items)
                .where(
                    endeavour_items.c.user_id == OWNER_ID,
                    endeavour_items.c.kind == "task",
                    endeavour_items.c.status != "done",
                    endeavour_items.c.archived_at.is_(None),
                    endeavour_items.c.due_at.is_not(None),
                    endeavour_items.c.due_at < tomorrow,
                )
                .order_by(endeavour_items.c.due_at)
            )
            .mappings()
            .all()
        )
        cache: dict[UUID, Container] = {}
        tasks = []
        for row in rows:
            container_row = owned_container(conn, row["endeavour_id"])
            tasks.append(
                DueTask(
                    item=item_present(conn, row, zone),
                    container=_container_cache(conn, cache, row["endeavour_id"]),
                    breadcrumb=_crumbs(conn, container_row, row),
                )
            )
        return Due(tasks=tasks)


@router.get("/week")
def week(_: Authorised) -> WeekBoard:
    with database.engine().begin() as conn:
        zone: ZoneInfo = zone_of(conn)
        rows = (
            conn.execute(
                select(endeavour_items)
                .where(
                    endeavour_items.c.user_id == OWNER_ID,
                    endeavour_items.c.kind == "commitment",
                    endeavour_items.c.archived_at.is_(None),
                )
                .order_by(
                    endeavour_items.c.endeavour_id,
                    endeavour_items.c.sort_order,
                    func.lower(endeavour_items.c.name),
                )
            )
            .mappings()
            .all()
        )
        cache: dict[UUID, Container] = {}
        commitments = []
        for row in rows:
            item = item_present(conn, row, zone)
            container_row = owned_container(conn, row["endeavour_id"])
            commitments.append(
                WeekCommitment(
                    item=item,
                    container=_container_cache(conn, cache, row["endeavour_id"]),
                    breadcrumb=_crumbs(conn, container_row, row),
                    this_week=item.recent_weeks[-1].count if item.recent_weeks else 0,
                    target=item.times_per_week or 1,
                )
            )
        return WeekBoard(commitments=commitments)


@router.post("/endeavours", status_code=201)
def create_endeavour(data: ContainerCreate, _: Authorised) -> Container:
    def operation(conn: Connection) -> tuple[Container, str, UUID | None]:
        ensure_general(conn)
        if _same_container_name(conn, data.name, None):
            raise HTTPException(409, "An Endeavour with that name already exists.")
        order = (
            data.sort_order
            if data.sort_order is not None
            else next_container_order(conn)
        )
        now = datetime.now(UTC)
        row = (
            conn.execute(
                endeavours.insert()
                .values(
                    user_id=OWNER_ID,
                    name=data.name,
                    why=data.why,
                    description=data.description,
                    colour=data.colour,
                    icon=data.icon,
                    review_cadence=data.review_cadence,
                    next_review_on=data.next_review_on,
                    status=data.status,
                    sort_order=order,
                    is_general=False,
                    created_at=now,
                    updated_at=now,
                )
                .returning(endeavours)
            )
            .mappings()
            .one()
        )
        return (
            container_present(conn, row, local_today(zone_of(conn))),
            f"Created Endeavour '{data.name}'.",
            row["id"],
        )

    return _perform(
        "create_endeavour",
        "endeavour",
        None,
        data.model_dump(mode="json"),
        operation,
    )


@router.patch("/endeavours/{endeavour_id}")
def update_endeavour(
    endeavour_id: UUID, data: ContainerUpdate, _: Authorised
) -> Container:
    def operation(conn: Connection) -> tuple[Container, str, UUID | None]:
        row = owned_container(conn, endeavour_id)
        changes = data.model_dump(exclude_unset=True)
        for key, value in changes.items():
            if value is None and key not in ("next_review_on",):
                raise HTTPException(422, "Check the supplied fields.")
        if row["is_general"] and "name" in changes and changes["name"] != row["name"]:
            raise HTTPException(409, "General cannot be renamed.")
        if "name" in changes and _same_container_name(
            conn, changes["name"], endeavour_id
        ):
            raise HTTPException(409, "An Endeavour with that name already exists.")
        if changes:
            changes["updated_at"] = datetime.now(UTC)
            row = (
                conn.execute(
                    endeavours.update()
                    .where(
                        endeavours.c.id == endeavour_id,
                        endeavours.c.user_id == OWNER_ID,
                    )
                    .values(**changes)
                    .returning(endeavours)
                )
                .mappings()
                .one()
            )
        return (
            container_present(conn, row, local_today(zone_of(conn))),
            f"Updated Endeavour '{row['name']}'.",
            endeavour_id,
        )

    return _perform(
        "update_endeavour",
        "endeavour",
        endeavour_id,
        data.model_dump(mode="json", exclude_unset=True),
        operation,
    )


def _archive_endeavour(
    endeavour_id: UUID, archived: bool
) -> Callable[[Connection], tuple[Container, str, UUID | None]]:
    def operation(conn: Connection) -> tuple[Container, str, UUID | None]:
        row = owned_container(conn, endeavour_id)
        if row["is_general"]:
            raise HTTPException(409, "General cannot be archived.")
        if not archived and _same_container_name(conn, row["name"], endeavour_id):
            raise HTTPException(
                409, "An active Endeavour with that name already exists."
            )
        now = datetime.now(UTC)
        row = (
            conn.execute(
                endeavours.update()
                .where(
                    endeavours.c.id == endeavour_id,
                    endeavours.c.user_id == OWNER_ID,
                )
                .values(archived_at=now if archived else None, updated_at=now)
                .returning(endeavours)
            )
            .mappings()
            .one()
        )
        verb = "Archived" if archived else "Restored"
        return (
            container_present(conn, row, local_today(zone_of(conn))),
            f"{verb} Endeavour '{row['name']}'.",
            endeavour_id,
        )

    return operation


@router.post("/endeavours/{endeavour_id}/archive")
def archive_endeavour(endeavour_id: UUID, _: Authorised) -> Container:
    return _perform(
        "archive_endeavour",
        "endeavour",
        endeavour_id,
        {},
        _archive_endeavour(endeavour_id, True),
    )


@router.post("/endeavours/{endeavour_id}/restore")
def restore_endeavour(endeavour_id: UUID, _: Authorised) -> Container:
    return _perform(
        "restore_endeavour",
        "endeavour",
        endeavour_id,
        {},
        _archive_endeavour(endeavour_id, False),
    )


@router.post("/items", status_code=201)
def create_item(data: ItemCreate, _: Authorised) -> Item:
    def operation(conn: Connection) -> tuple[Item, str, UUID | None]:
        ensure_general(conn)
        owned_container(conn, data.endeavour_id)
        validate_item(data.kind, data.status, data.times_per_week)
        validate_parent(conn, data.kind, data.parent_item_id, data.endeavour_id)
        if sibling_clash(conn, data.endeavour_id, data.name, data.parent_item_id):
            raise HTTPException(409, "An item with that name already exists.")
        order = (
            data.sort_order
            if data.sort_order is not None
            else next_item_order(conn, data.endeavour_id, data.parent_item_id)
        )
        now = datetime.now(UTC)
        row = (
            conn.execute(
                endeavour_items.insert()
                .values(
                    user_id=OWNER_ID,
                    endeavour_id=data.endeavour_id,
                    parent_item_id=data.parent_item_id,
                    kind=data.kind,
                    name=data.name,
                    description=data.description,
                    status=data.status,
                    priority=data.priority,
                    due_at=data.due_at,
                    target_at=data.target_at,
                    times_per_week=data.times_per_week,
                    completed_at=now if data.status == "done" else None,
                    sort_order=order,
                    created_at=now,
                    updated_at=now,
                )
                .returning(endeavour_items)
            )
            .mappings()
            .one()
        )
        return (
            item_present(conn, row, zone_of(conn)),
            f"Created {data.kind} '{data.name}'.",
            row["id"],
        )

    return _perform(
        "create_item", "item", None, data.model_dump(mode="json"), operation
    )


@router.patch("/items/{item_id}")
def update_item(item_id: UUID, data: ItemUpdate, _: Authorised) -> Item:
    def operation(conn: Connection) -> tuple[Item, str, UUID | None]:
        row = owned_item(conn, item_id)
        changes = data.model_dump(exclude_unset=True)
        for key, value in changes.items():
            if value is None and key not in (
                "due_at",
                "target_at",
                "times_per_week",
            ):
                raise HTTPException(422, "Check the supplied fields.")
        kind = row["kind"]
        status = changes.get("status", row["status"])
        times = changes.get("times_per_week", row["times_per_week"])
        validate_item(kind, status, times)
        if "name" in changes and sibling_clash(
            conn,
            row["endeavour_id"],
            changes["name"],
            row["parent_item_id"],
            exclude=item_id,
        ):
            raise HTTPException(409, "An item with that name already exists.")
        now = datetime.now(UTC)
        if "status" in changes and status != row["status"]:
            changes["completed_at"] = now if status == "done" else None
        if changes:
            changes["updated_at"] = now
            row = (
                conn.execute(
                    endeavour_items.update()
                    .where(
                        endeavour_items.c.id == item_id,
                        endeavour_items.c.user_id == OWNER_ID,
                    )
                    .values(**changes)
                    .returning(endeavour_items)
                )
                .mappings()
                .one()
            )
        return (
            item_present(conn, row, zone_of(conn)),
            f"Updated item '{row['name']}'.",
            item_id,
        )

    return _perform(
        "update_item",
        "item",
        item_id,
        data.model_dump(mode="json", exclude_unset=True),
        operation,
    )


@router.post("/items/{item_id}/move")
def move_item(item_id: UUID, data: ItemMove, _: Authorised) -> Item:
    def operation(conn: Connection) -> tuple[Item, str, UUID | None]:
        row = owned_item(conn, item_id)
        endeavour_id = data.endeavour_id or row["endeavour_id"]
        owned_container(conn, endeavour_id)
        if data.parent_item_id is not None:
            if data.parent_item_id == item_id:
                raise HTTPException(409, "An item cannot move inside itself.")
            if is_descendant(conn, item_id, data.parent_item_id):
                raise HTTPException(409, "An item cannot move inside itself.")
        validate_parent(
            conn,
            row["kind"],
            data.parent_item_id,
            endeavour_id,
            item_id=item_id,
        )
        if sibling_clash(
            conn,
            endeavour_id,
            row["name"],
            data.parent_item_id,
            exclude=item_id,
        ):
            raise HTTPException(409, "An item with that name already exists.")
        moved = (
            endeavour_id != row["endeavour_id"]
            or data.parent_item_id != row["parent_item_id"]
        )
        order = (
            next_item_order(conn, endeavour_id, data.parent_item_id)
            if moved
            else row["sort_order"]
        )
        row = (
            conn.execute(
                endeavour_items.update()
                .where(
                    endeavour_items.c.id == item_id,
                    endeavour_items.c.user_id == OWNER_ID,
                )
                .values(
                    endeavour_id=endeavour_id,
                    parent_item_id=data.parent_item_id,
                    sort_order=order,
                    updated_at=datetime.now(UTC),
                )
                .returning(endeavour_items)
            )
            .mappings()
            .one()
        )
        return (
            item_present(conn, row, zone_of(conn)),
            f"Moved item '{row['name']}'.",
            item_id,
        )

    return _perform(
        "move_item", "item", item_id, data.model_dump(mode="json"), operation
    )


def _archive_item(
    item_id: UUID, archived: bool
) -> Callable[[Connection], tuple[Item, str, UUID | None]]:
    def operation(conn: Connection) -> tuple[Item, str, UUID | None]:
        row = owned_item(conn, item_id)
        if not archived and sibling_clash(
            conn,
            row["endeavour_id"],
            row["name"],
            row["parent_item_id"],
            exclude=item_id,
        ):
            raise HTTPException(409, "An active item with that name already exists.")
        now = datetime.now(UTC)
        row = (
            conn.execute(
                endeavour_items.update()
                .where(
                    endeavour_items.c.id == item_id,
                    endeavour_items.c.user_id == OWNER_ID,
                )
                .values(archived_at=now if archived else None, updated_at=now)
                .returning(endeavour_items)
            )
            .mappings()
            .one()
        )
        verb = "Archived" if archived else "Restored"
        return (
            item_present(conn, row, zone_of(conn)),
            f"{verb} item '{row['name']}'.",
            item_id,
        )

    return operation


@router.post("/items/{item_id}/archive")
def archive_item(item_id: UUID, _: Authorised) -> Item:
    return _perform(
        "archive_item",
        "item",
        item_id,
        {},
        _archive_item(item_id, True),
    )


@router.post("/items/{item_id}/restore")
def restore_item(item_id: UUID, _: Authorised) -> Item:
    return _perform(
        "restore_item",
        "item",
        item_id,
        {},
        _archive_item(item_id, False),
    )


@router.post("/items/{item_id}/checkin")
def check_in(item_id: UUID, _: Authorised) -> Item:
    def operation(conn: Connection) -> tuple[Item, str, UUID | None]:
        row = owned_item(conn, item_id)
        if row["kind"] != "commitment":
            raise HTTPException(422, "Only commitments can be checked in.")
        if row["status"] == "paused":
            raise HTTPException(409, "This commitment is paused.")
        zone = zone_of(conn)
        today = local_today(zone)
        existing = conn.scalar(
            select(checkins.c.id).where(
                checkins.c.user_id == OWNER_ID,
                checkins.c.endeavour_id == item_id,
                checkins.c.completed_on == today,
            )
        )
        if not existing:
            conn.execute(
                checkins.insert().values(
                    user_id=OWNER_ID,
                    endeavour_id=item_id,
                    completed_on=today,
                )
            )
            conn.execute(
                endeavour_items.update()
                .where(
                    endeavour_items.c.id == item_id,
                    endeavour_items.c.user_id == OWNER_ID,
                )
                .values(updated_at=datetime.now(UTC))
            )
        return (
            item_present(conn, owned_item(conn, item_id), zone),
            f"Checked in '{row['name']}'.",
            item_id,
        )

    return _perform("check_in", "item", item_id, {}, operation)


@router.delete("/items/{item_id}/checkin")
def undo_check_in(item_id: UUID, _: Authorised) -> Item:
    def operation(conn: Connection) -> tuple[Item, str, UUID | None]:
        row = owned_item(conn, item_id)
        if row["kind"] != "commitment":
            raise HTTPException(422, "Only commitments have check-ins.")
        zone = zone_of(conn)
        today = local_today(zone)
        removed = conn.execute(
            checkins.delete().where(
                checkins.c.user_id == OWNER_ID,
                checkins.c.endeavour_id == item_id,
                checkins.c.completed_on == today,
            )
        ).rowcount
        if removed:
            conn.execute(
                endeavour_items.update()
                .where(
                    endeavour_items.c.id == item_id,
                    endeavour_items.c.user_id == OWNER_ID,
                )
                .values(updated_at=datetime.now(UTC))
            )
        return (
            item_present(conn, owned_item(conn, item_id), zone),
            f"Undid check-in for '{row['name']}'.",
            item_id,
        )

    return _perform("undo_check_in", "item", item_id, {}, operation)


@router.post("/items/{item_id}/links", status_code=201)
def add_link(item_id: UUID, data: LinkCreate, _: Authorised) -> Item:
    def operation(conn: Connection) -> tuple[Item, str, UUID | None]:
        row = owned_item(conn, item_id)
        if data.target_id == item_id:
            raise HTTPException(422, "An item cannot link to itself.")
        target = owned_item(conn, data.target_id)
        if target["endeavour_id"] != row["endeavour_id"]:
            raise HTTPException(422, "Links must stay inside one Endeavour.")
        first, second = pair(item_id, data.target_id)
        existing = conn.scalar(
            select(links.c.id).where(
                links.c.user_id == OWNER_ID,
                links.c.from_id == first,
                links.c.to_id == second,
            )
        )
        if not existing:
            conn.execute(
                links.insert().values(user_id=OWNER_ID, from_id=first, to_id=second)
            )
        return (
            item_present(conn, owned_item(conn, item_id), zone_of(conn)),
            f"Linked '{row['name']}' to '{target['name']}'.",
            item_id,
        )

    return _perform(
        "link_items", "item", item_id, data.model_dump(mode="json"), operation
    )


@router.delete("/items/{item_id}/links/{target_id}")
def remove_link(item_id: UUID, target_id: UUID, _: Authorised) -> Item:
    def operation(conn: Connection) -> tuple[Item, str, UUID | None]:
        row = owned_item(conn, item_id)
        owned_item(conn, target_id)
        first, second = pair(item_id, target_id)
        conn.execute(
            links.delete().where(
                links.c.user_id == OWNER_ID,
                links.c.from_id == first,
                links.c.to_id == second,
            )
        )
        return (
            item_present(conn, owned_item(conn, item_id), zone_of(conn)),
            f"Unlinked '{row['name']}'.",
            item_id,
        )

    return _perform("unlink_items", "item", item_id, {}, operation)


@router.get("/notes")
def search_notes(
    _: Authorised,
    q: Annotated[str | None, Query(max_length=80)] = None,
) -> note_store.Notes:
    """Search notes by title, tags, path and full body text."""
    with database.engine().begin() as conn:
        summaries = note_store.list_notes(conn)
        needle = (q or "").strip().lower()
        if needle:
            matched: list[note_store.NoteSummary] = []
            for summary in summaries:
                if _note_matches(summary, needle):
                    matched.append(summary)
                    continue
                try:
                    detail = note_store.note_detail(conn, summary.id)
                except ValueError:
                    continue
                if needle in detail.content.lower():
                    matched.append(summary)
            summaries = matched
        return note_store.Notes(
            vault=note_store.vault(),
            writable=note_store.writable(),
            notes=summaries,
        )


@router.get("/notes/{note_id}")
def read_note(note_id: str, _: Authorised) -> note_store.NoteDetail:
    """Return one note with its body, tags and parent links."""
    with database.engine().begin() as conn:
        try:
            return note_store.note_detail(conn, note_id)
        except ValueError:
            raise HTTPException(404, "Note not found.") from None


@router.post("/notes", status_code=201)
def create_note(data: note_store.CreateNote, _: Authorised) -> note_store.NoteDetail:
    """Create a note in the vault, optionally linked to an Endeavour or item."""

    def operation(conn: Connection) -> tuple[note_store.NoteDetail, str]:
        _note_writable()
        note = note_store.create_note(conn, data)
        return note, f"Created note '{note.title}'."

    return _note_write("create_note", operation)


@router.patch("/notes/{note_id}")
def update_note(
    note_id: str, data: note_store.UpdateNote, _: Authorised
) -> note_store.NoteDetail:
    """Edit a note's title, body, tags or links after an etag check."""

    def operation(conn: Connection) -> tuple[note_store.NoteDetail, str]:
        _note_writable()
        try:
            note = note_store.update_note(conn, note_id, data)
        except ValueError:
            raise HTTPException(404, "Note not found.") from None
        return note, f"Updated note '{note.title}'."

    return _note_write("update_note", operation)


__all__ = ["router"]
