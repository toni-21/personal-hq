"""Owner Endeavours: life-area containers and their typed items."""

from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ColumnElement,
    Connection,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    RowMapping,
    SmallInteger,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    and_,
    func,
    or_,
    select,
)
from sqlalchemy.exc import IntegrityError

from app import auth, database
from app.owner import OWNER_ID, account, metadata

path = "/api/endeavours"
items_path = "/api/items"
router = APIRouter(prefix=path)
items_router = APIRouter(prefix=items_path)

stamp = DateTime(timezone=True)

# Containers: a flat list of life areas. A seeded General holds standalone items.
endeavours = Table(
    "endeavours",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("user_id", Integer, nullable=False, default=OWNER_ID),
    Column("name", String(80), nullable=False),
    Column("why", Text, nullable=False, default=""),
    Column("description", Text, nullable=False, default=""),
    Column("colour", String(7), nullable=False, default="#5ab9fc"),
    Column("icon", String(64), nullable=False, default="Layers"),
    Column("review_cadence", String(16), nullable=False, default="none"),
    Column("next_review_on", Date),
    Column("status", String(16), nullable=False, default="active"),
    Column("sort_order", Integer, nullable=False, default=0),
    Column("archived_at", stamp),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("is_general", Boolean, nullable=False, default=False),
    CheckConstraint("status IN ('active','paused')", name="endeavours_status_check"),
    CheckConstraint(
        "review_cadence IN ('none','weekly','monthly','quarterly')",
        name="endeavours_review_check",
    ),
)

Index(
    "endeavours_active_name_idx",
    endeavours.c.user_id,
    func.lower(endeavours.c.name),
    unique=True,
    sqlite_where=endeavours.c.archived_at.is_(None),
    postgresql_where=endeavours.c.archived_at.is_(None),
)
Index(
    "endeavours_general_idx",
    endeavours.c.user_id,
    unique=True,
    sqlite_where=endeavours.c.is_general.is_(True),
    postgresql_where=endeavours.c.is_general.is_(True),
)
Index(
    "endeavours_user_sort_idx",
    endeavours.c.user_id,
    endeavours.c.sort_order,
    func.lower(endeavours.c.name),
)

# Items: goals, projects, milestones, tasks and commitments inside one container.
endeavour_items = Table(
    "endeavour_items",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("user_id", Integer, nullable=False, default=OWNER_ID),
    Column(
        "endeavour_id",
        Uuid,
        ForeignKey("endeavours.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "parent_item_id",
        Uuid,
        ForeignKey("endeavour_items.id", ondelete="SET NULL"),
    ),
    Column("kind", String(16), nullable=False),
    Column("name", String(80), nullable=False),
    Column("description", Text, nullable=False, default=""),
    Column("status", String(16), nullable=False, default="active"),
    Column("priority", SmallInteger, nullable=False, default=0),
    Column("due_at", stamp),
    Column("target_at", stamp),
    Column("times_per_week", SmallInteger),
    Column("completed_at", stamp),
    Column("sort_order", Integer, nullable=False, default=0),
    Column("archived_at", stamp),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    CheckConstraint(
        "kind IN ('goal','project','milestone','task','commitment')",
        name="endeavour_items_kind_check",
    ),
    CheckConstraint(
        "status IN ('active','paused','done')",
        name="endeavour_items_status_check",
    ),
    CheckConstraint("priority BETWEEN 0 AND 3", name="endeavour_items_priority_check"),
    CheckConstraint(
        "times_per_week IS NULL OR times_per_week BETWEEN 1 AND 7",
        name="endeavour_items_weekly_check",
    ),
    CheckConstraint(
        "parent_item_id IS NULL OR parent_item_id <> id",
        name="endeavour_items_parent_check",
    ),
    CheckConstraint(
        "kind <> 'commitment' OR (times_per_week IS NOT NULL AND status <> 'done')",
        name="endeavour_items_commitment_check",
    ),
)

Index(
    "endeavour_items_root_name_idx",
    endeavour_items.c.user_id,
    endeavour_items.c.endeavour_id,
    func.lower(endeavour_items.c.name),
    unique=True,
    sqlite_where=and_(
        endeavour_items.c.archived_at.is_(None),
        endeavour_items.c.parent_item_id.is_(None),
    ),
    postgresql_where=and_(
        endeavour_items.c.archived_at.is_(None),
        endeavour_items.c.parent_item_id.is_(None),
    ),
)
Index(
    "endeavour_items_sibling_name_idx",
    endeavour_items.c.user_id,
    endeavour_items.c.endeavour_id,
    endeavour_items.c.parent_item_id,
    func.lower(endeavour_items.c.name),
    unique=True,
    sqlite_where=and_(
        endeavour_items.c.archived_at.is_(None),
        endeavour_items.c.parent_item_id.is_not(None),
    ),
    postgresql_where=and_(
        endeavour_items.c.archived_at.is_(None),
        endeavour_items.c.parent_item_id.is_not(None),
    ),
)
Index(
    "endeavour_items_parent_sort_idx",
    endeavour_items.c.user_id,
    endeavour_items.c.endeavour_id,
    endeavour_items.c.parent_item_id,
    endeavour_items.c.sort_order,
    func.lower(endeavour_items.c.name),
)

links = Table(
    "endeavour_links",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("user_id", Integer, nullable=False, default=OWNER_ID),
    Column(
        "from_id",
        Uuid,
        ForeignKey("endeavour_items.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "to_id",
        Uuid,
        ForeignKey("endeavour_items.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    CheckConstraint("from_id < to_id", name="endeavour_links_order_check"),
    UniqueConstraint("from_id", "to_id", name="endeavour_links_pair_key"),
)
Index("endeavour_links_user_idx", links.c.user_id, links.c.from_id)

checkins = Table(
    "commitment_checkins",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("user_id", Integer, nullable=False, default=OWNER_ID),
    Column(
        "endeavour_id",
        Uuid,
        ForeignKey("endeavour_items.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("completed_on", Date, nullable=False),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    UniqueConstraint(
        "endeavour_id", "completed_on", name="commitment_checkins_day_key"
    ),
)
Index("commitment_checkins_user_date_idx", checkins.c.user_id, checkins.c.completed_on)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Colour = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Icon = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]
ItemKind = Literal["goal", "project", "milestone", "task", "commitment"]
ItemStatus = Literal["active", "paused", "done"]
ContainerStatus = Literal["active", "paused"]
ReviewCadence = Literal["none", "weekly", "monthly", "quarterly"]

# Items that may sit under each kind. Goals and projects are containers-only.
ALLOWED_PARENTS: dict[str, frozenset[str]] = {
    "goal": frozenset(),
    "project": frozenset(),
    "milestone": frozenset({"goal", "project"}),
    "task": frozenset({"goal", "project", "milestone"}),
    "commitment": frozenset({"goal", "project", "milestone"}),
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def _as_uuid(value: object) -> object:
    return UUID(value) if isinstance(value, str) else value


def _as_moment(value: object) -> object:
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    return value


def _as_day(value: object) -> object:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    return value


UuidValue = Annotated[UUID, BeforeValidator(_as_uuid)]
Moment = Annotated[datetime, BeforeValidator(_as_moment)]
Day = Annotated[date, BeforeValidator(_as_day)]


def _printable(value: str | None) -> str | None:
    if value is not None and not value.isprintable():
        raise ValueError("Invalid name")
    return value


class ContainerCreate(Strict):
    name: Name
    why: Description = ""
    description: Description = ""
    colour: Colour = "#5ab9fc"
    icon: Icon = "Layers"
    review_cadence: ReviewCadence = "none"
    next_review_on: Day | None = None
    status: ContainerStatus = "active"
    sort_order: int | None = Field(default=None, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def printable(cls, value: str) -> str:
        return _printable(value) or ""


class ContainerUpdate(Strict):
    name: Name | None = None
    why: Description | None = None
    description: Description | None = None
    colour: Colour | None = None
    icon: Icon | None = None
    review_cadence: ReviewCadence | None = None
    next_review_on: Day | None = None
    status: ContainerStatus | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def printable(cls, value: str | None) -> str | None:
        return _printable(value)


class ItemCreate(Strict):
    endeavour_id: UuidValue
    parent_item_id: UuidValue | None = None
    kind: ItemKind
    name: Name
    description: Description = ""
    status: ItemStatus = "active"
    priority: int = Field(default=0, ge=0, le=3)
    due_at: Moment | None = None
    target_at: Moment | None = None
    times_per_week: int | None = Field(default=None, ge=1, le=7)
    sort_order: int | None = Field(default=None, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def printable(cls, value: str) -> str:
        return _printable(value) or ""


class ItemUpdate(Strict):
    name: Name | None = None
    description: Description | None = None
    status: ItemStatus | None = None
    priority: int | None = Field(default=None, ge=0, le=3)
    due_at: Moment | None = None
    target_at: Moment | None = None
    times_per_week: int | None = Field(default=None, ge=1, le=7)
    sort_order: int | None = Field(default=None, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def printable(cls, value: str | None) -> str | None:
        return _printable(value)


class ItemMove(Strict):
    endeavour_id: UuidValue | None = None
    parent_item_id: UuidValue | None = None


class LinkCreate(Strict):
    target_id: UuidValue


class Week(BaseModel):
    week_start: date
    count: int
    met: bool


class Container(BaseModel):
    id: UUID
    name: str
    why: str
    description: str
    colour: str
    icon: str
    review_cadence: ReviewCadence
    next_review_on: date | None
    status: ContainerStatus
    sort_order: int
    created_at: datetime
    updated_at: datetime
    archived: bool
    is_general: bool
    item_count: int
    open_item_count: int
    review_due: bool


class Item(BaseModel):
    id: UUID
    endeavour_id: UUID
    parent_item_id: UUID | None
    kind: ItemKind
    name: str
    description: str
    status: ItemStatus
    priority: int
    due_at: datetime | None
    target_at: datetime | None
    times_per_week: int | None
    completed_at: datetime | None
    sort_order: int
    created_at: datetime
    updated_at: datetime
    archived: bool
    linked_ids: list[UUID]
    checkin_dates: list[date]
    streak_weeks: int
    recent_weeks: list[Week]


def local_today(zone: ZoneInfo) -> date:
    return datetime.now(zone).date()


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def zone_of(conn: Connection) -> ZoneInfo:
    name = conn.scalar(select(account.c.timezone))
    return ZoneInfo(name or "UTC")


def ensure_general(conn: Connection) -> RowMapping:
    """Return the owner's General container, creating it on first use."""
    query = select(endeavours).where(
        endeavours.c.user_id == OWNER_ID,
        endeavours.c.is_general.is_(True),
    )
    row = conn.execute(query).mappings().one_or_none()
    if row:
        return row
    now = datetime.now(UTC)
    order = conn.scalar(
        select(func.coalesce(func.max(endeavours.c.sort_order), -1) + 1).where(
            endeavours.c.user_id == OWNER_ID
        )
    )
    # The dashboard asks for containers and items at the same time, so two
    # requests can both miss General and race to create it. The loser hits the
    # partial unique index; keep that failure inside a savepoint so its caller
    # survives, then read the row the winner committed.
    try:
        with conn.begin_nested():
            return (
                conn.execute(
                    endeavours.insert()
                    .values(
                        user_id=OWNER_ID,
                        name="General",
                        why="",
                        description="",
                        colour="#5ab9fc",
                        icon="Layers",
                        review_cadence="none",
                        status="active",
                        sort_order=int(order or 0),
                        is_general=True,
                        created_at=now,
                        updated_at=now,
                    )
                    .returning(endeavours)
                )
                .mappings()
                .one()
            )
    except IntegrityError:
        row = conn.execute(query).mappings().one_or_none()
        if row:
            return row
        raise


def owned_container(conn: Connection, endeavour_id: UUID) -> RowMapping:
    row = (
        conn.execute(
            select(endeavours).where(
                endeavours.c.id == endeavour_id,
                endeavours.c.user_id == OWNER_ID,
            )
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(404, "Endeavour not found.")
    return row


def owned_item(conn: Connection, item_id: UUID) -> RowMapping:
    row = (
        conn.execute(
            select(endeavour_items).where(
                endeavour_items.c.id == item_id,
                endeavour_items.c.user_id == OWNER_ID,
            )
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(404, "Item not found.")
    return row


def _same_container_name(conn: Connection, name: str, exclude: UUID | None) -> bool:
    query = select(endeavours.c.id).where(
        endeavours.c.user_id == OWNER_ID,
        func.lower(endeavours.c.name) == name.lower(),
        endeavours.c.archived_at.is_(None),
    )
    if exclude is not None:
        query = query.where(endeavours.c.id != exclude)
    return bool(conn.scalar(query))


def _same_parent(parent_id: UUID | None) -> ColumnElement[bool]:
    if parent_id is None:
        return endeavour_items.c.parent_item_id.is_(None)
    return endeavour_items.c.parent_item_id == parent_id


def sibling_clash(
    conn: Connection,
    endeavour_id: UUID,
    name: str,
    parent_id: UUID | None,
    exclude: UUID | None = None,
) -> bool:
    query = select(endeavour_items.c.id).where(
        endeavour_items.c.user_id == OWNER_ID,
        endeavour_items.c.endeavour_id == endeavour_id,
        func.lower(endeavour_items.c.name) == name.lower(),
        endeavour_items.c.archived_at.is_(None),
        _same_parent(parent_id),
    )
    if exclude is not None:
        query = query.where(endeavour_items.c.id != exclude)
    return bool(conn.scalar(query))


def next_container_order(conn: Connection) -> int:
    highest = conn.scalar(
        select(func.coalesce(func.max(endeavours.c.sort_order), 0)).where(
            endeavours.c.user_id == OWNER_ID
        )
    )
    return int(highest or 0) + 1


def next_item_order(
    conn: Connection, endeavour_id: UUID, parent_id: UUID | None
) -> int:
    highest = conn.scalar(
        select(func.coalesce(func.max(endeavour_items.c.sort_order), 0)).where(
            endeavour_items.c.user_id == OWNER_ID,
            endeavour_items.c.endeavour_id == endeavour_id,
            _same_parent(parent_id),
        )
    )
    return int(highest or 0) + 1


def validate_parent(
    conn: Connection,
    kind: str,
    parent_id: UUID | None,
    endeavour_id: UUID,
    item_id: UUID | None = None,
) -> RowMapping | None:
    if parent_id is None:
        if kind == "milestone":
            raise HTTPException(422, "A milestone needs a goal or project.")
        return None
    if item_id is not None and parent_id == item_id:
        raise HTTPException(409, "An item cannot move inside itself.")
    parent = owned_item(conn, parent_id)
    if item_id is not None and is_descendant(conn, item_id, parent_id):
        raise HTTPException(409, "An item cannot move inside itself.")
    if parent["endeavour_id"] != endeavour_id:
        raise HTTPException(422, "A parent must belong to the same Endeavour.")
    if parent["kind"] not in ALLOWED_PARENTS[kind]:
        raise HTTPException(422, "That kind cannot sit under that parent.")
    return parent


def validate_item(kind: str, status: str, times_per_week: int | None) -> None:
    if kind == "commitment":
        if times_per_week is None:
            raise HTTPException(422, "A commitment needs a weekly target.")
        if status == "done":
            raise HTTPException(422, "Commitments cannot be marked done.")


def _aware(value: datetime | None) -> datetime | None:
    return auth.utc(value) if value is not None else None


def linked_ids(conn: Connection, item_id: UUID) -> list[UUID]:
    rows = conn.execute(
        select(links.c.from_id, links.c.to_id).where(
            links.c.user_id == OWNER_ID,
            or_(links.c.from_id == item_id, links.c.to_id == item_id),
        )
    ).all()
    found = {to_id if from_id == item_id else from_id for from_id, to_id in rows}
    return sorted(found, key=str)


def pair(first: UUID, second: UUID) -> tuple[UUID, UUID]:
    return (first, second) if first < second else (second, first)


def commitment_summary(
    conn: Connection, row: RowMapping, zone: ZoneInfo
) -> tuple[list[date], int, list[Week]]:
    target = row["times_per_week"] or 1
    current = week_start(local_today(zone))
    earliest = current - timedelta(weeks=52)
    completed = list(
        conn.scalars(
            select(checkins.c.completed_on)
            .where(
                checkins.c.user_id == OWNER_ID,
                checkins.c.endeavour_id == row["id"],
                checkins.c.completed_on >= earliest,
                checkins.c.completed_on <= current + timedelta(days=6),
            )
            .order_by(checkins.c.completed_on)
        )
    )
    counts = Counter(week_start(day) for day in completed)
    this_week = [
        day for day in completed if current <= day <= current + timedelta(days=6)
    ]

    recent = []
    for weeks_ago in (3, 2, 1, 0):
        start = current - timedelta(weeks=weeks_ago)
        count = counts.get(start, 0)
        recent.append(Week(week_start=start, count=count, met=count >= target))

    streak = 0
    if row["status"] != "paused":
        created = row["created_at"]
        floor = (
            week_start(auth.utc(created).astimezone(zone).date())
            if created is not None
            else current
        )
        cursor = current - timedelta(weeks=1)
        while cursor >= floor and streak < 52:
            if counts.get(cursor, 0) < target:
                break
            streak += 1
            cursor -= timedelta(weeks=1)
    return this_week, streak, recent


def container_present(conn: Connection, row: RowMapping, today: date) -> Container:
    counts = conn.execute(
        select(
            func.count(),
            func.count().filter(
                and_(
                    endeavour_items.c.status != "done",
                )
            ),
        ).where(
            endeavour_items.c.user_id == OWNER_ID,
            endeavour_items.c.endeavour_id == row["id"],
            endeavour_items.c.archived_at.is_(None),
        )
    ).one()
    review_due = bool(
        row["review_cadence"] != "none"
        and row["next_review_on"] is not None
        and row["next_review_on"] <= today
    )
    return Container(
        id=row["id"],
        name=row["name"],
        why=row["why"],
        description=row["description"],
        colour=row["colour"],
        icon=row["icon"],
        review_cadence=row["review_cadence"],
        next_review_on=row["next_review_on"],
        status=row["status"],
        sort_order=row["sort_order"],
        created_at=auth.utc(row["created_at"]),
        updated_at=auth.utc(row["updated_at"]),
        archived=row["archived_at"] is not None,
        is_general=row["is_general"],
        item_count=int(counts[0] or 0),
        open_item_count=int(counts[1] or 0),
        review_due=review_due,
    )


def item_present(conn: Connection, row: RowMapping, zone: ZoneInfo) -> Item:
    if row["kind"] == "commitment":
        checkin_dates, streak_weeks, recent_weeks = commitment_summary(conn, row, zone)
    else:
        checkin_dates, streak_weeks, recent_weeks = [], 0, []
    return Item(
        id=row["id"],
        endeavour_id=row["endeavour_id"],
        parent_item_id=row["parent_item_id"],
        kind=row["kind"],
        name=row["name"],
        description=row["description"],
        status=row["status"],
        priority=row["priority"],
        due_at=_aware(row["due_at"]),
        target_at=_aware(row["target_at"]),
        times_per_week=row["times_per_week"],
        completed_at=_aware(row["completed_at"]),
        sort_order=row["sort_order"],
        created_at=auth.utc(row["created_at"]),
        updated_at=auth.utc(row["updated_at"]),
        archived=row["archived_at"] is not None,
        linked_ids=linked_ids(conn, row["id"]),
        checkin_dates=checkin_dates,
        streak_weeks=streak_weeks,
        recent_weeks=recent_weeks,
    )


def is_descendant(conn: Connection, item_id: UUID, candidate: UUID) -> bool:
    base = select(endeavour_items.c.id).where(
        endeavour_items.c.id == item_id,
        endeavour_items.c.user_id == OWNER_ID,
    )
    subtree = base.cte("item_subtree", recursive=True)
    subtree = subtree.union_all(
        select(endeavour_items.c.id)
        .join(subtree, endeavour_items.c.parent_item_id == subtree.c.id)
        .where(endeavour_items.c.user_id == OWNER_ID)
    )
    return bool(conn.scalar(select(subtree.c.id).where(subtree.c.id == candidate)))


@router.get("")
def containers(request: Request) -> list[Container]:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        ensure_general(conn)
        rows = (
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
        today = local_today(zone_of(conn))
        return [container_present(conn, row, today) for row in rows]


@router.get("/{endeavour_id}")
def read_container(request: Request, endeavour_id: UUID) -> Container:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        row = owned_container(conn, endeavour_id)
        return container_present(conn, row, local_today(zone_of(conn)))


@router.post("", status_code=201)
def create_container(request: Request, data: ContainerCreate) -> Container:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return container_present(conn, row, local_today(zone_of(conn)))


@router.patch("/{endeavour_id}")
def edit_container(
    request: Request, endeavour_id: UUID, data: ContainerUpdate
) -> Container:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return container_present(conn, row, local_today(zone_of(conn)))


def set_container_archived(
    request: Request, endeavour_id: UUID, archived: bool
) -> Container:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return container_present(conn, row, local_today(zone_of(conn)))


@router.post("/{endeavour_id}/archive")
def archive_container(request: Request, endeavour_id: UUID) -> Container:
    return set_container_archived(request, endeavour_id, True)


@router.post("/{endeavour_id}/restore")
def restore_container(request: Request, endeavour_id: UUID) -> Container:
    return set_container_archived(request, endeavour_id, False)


@router.delete("/{endeavour_id}", status_code=204)
def delete_container(request: Request, endeavour_id: UUID) -> None:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        row = owned_container(conn, endeavour_id)
        if row["is_general"]:
            raise HTTPException(409, "General cannot be deleted.")
        ids = list(
            conn.scalars(
                select(endeavour_items.c.id).where(
                    endeavour_items.c.user_id == OWNER_ID,
                    endeavour_items.c.endeavour_id == endeavour_id,
                )
            )
        )
        if ids:
            conn.execute(
                links.delete().where(
                    or_(links.c.from_id.in_(ids), links.c.to_id.in_(ids))
                )
            )
            conn.execute(checkins.delete().where(checkins.c.endeavour_id.in_(ids)))
            conn.execute(
                endeavour_items.delete().where(
                    endeavour_items.c.user_id == OWNER_ID,
                    endeavour_items.c.endeavour_id == endeavour_id,
                )
            )
        conn.execute(
            endeavours.delete().where(
                endeavours.c.id == endeavour_id,
                endeavours.c.user_id == OWNER_ID,
            )
        )


@router.get("/{endeavour_id}/items")
def container_items(request: Request, endeavour_id: UUID) -> list[Item]:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        owned_container(conn, endeavour_id)
        rows = (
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
        zone = zone_of(conn)
        return [item_present(conn, row, zone) for row in rows]


@items_router.get("")
def items(request: Request, endeavour_id: UUID | None = None) -> list[Item]:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        ensure_general(conn)
        query = select(endeavour_items).where(endeavour_items.c.user_id == OWNER_ID)
        if endeavour_id is not None:
            owned_container(conn, endeavour_id)
            query = query.where(endeavour_items.c.endeavour_id == endeavour_id)
        rows = (
            conn.execute(
                query.order_by(
                    endeavour_items.c.endeavour_id,
                    endeavour_items.c.sort_order,
                    func.lower(endeavour_items.c.name),
                )
            )
            .mappings()
            .all()
        )
        zone = zone_of(conn)
        return [item_present(conn, row, zone) for row in rows]


@items_router.get("/{item_id}")
def read_item(request: Request, item_id: UUID) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        row = owned_item(conn, item_id)
        return item_present(conn, row, zone_of(conn))


@items_router.post("", status_code=201)
def create_item(request: Request, data: ItemCreate) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return item_present(conn, row, zone_of(conn))


@items_router.patch("/{item_id}")
def edit_item(request: Request, item_id: UUID, data: ItemUpdate) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return item_present(conn, row, zone_of(conn))


@items_router.post("/{item_id}/move")
def move_item(request: Request, item_id: UUID, data: ItemMove) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return item_present(conn, row, zone_of(conn))


def set_item_archived(request: Request, item_id: UUID, archived: bool) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return item_present(conn, row, zone_of(conn))


@items_router.post("/{item_id}/archive")
def archive_item(request: Request, item_id: UUID) -> Item:
    return set_item_archived(request, item_id, True)


@items_router.post("/{item_id}/restore")
def restore_item(request: Request, item_id: UUID) -> Item:
    return set_item_archived(request, item_id, False)


def descendants_of(conn: Connection, item_id: UUID) -> set[UUID]:
    rows = conn.execute(
        select(endeavour_items.c.id, endeavour_items.c.parent_item_id).where(
            endeavour_items.c.user_id == OWNER_ID
        )
    ).all()
    children: dict[UUID | None, list[UUID]] = {}
    for row_id, parent_id in rows:
        children.setdefault(parent_id, []).append(row_id)
    found: set[UUID] = set()
    stack = [item_id]
    while stack:
        current = stack.pop()
        if current in found:
            continue
        found.add(current)
        stack.extend(children.get(current, []))
    return found


@items_router.delete("/{item_id}", status_code=204)
def delete_item(request: Request, item_id: UUID) -> None:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        owned_item(conn, item_id)
        ids = descendants_of(conn, item_id)
        conn.execute(
            links.delete().where(or_(links.c.from_id.in_(ids), links.c.to_id.in_(ids)))
        )
        conn.execute(checkins.delete().where(checkins.c.endeavour_id.in_(ids)))
        conn.execute(
            endeavour_items.delete().where(
                endeavour_items.c.user_id == OWNER_ID,
                endeavour_items.c.id.in_(ids),
            )
        )


@items_router.post("/{item_id}/checkin")
def checkin(request: Request, item_id: UUID) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return item_present(conn, owned_item(conn, item_id), zone)


@items_router.delete("/{item_id}/checkin")
def undo_checkin(request: Request, item_id: UUID) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return item_present(conn, owned_item(conn, item_id), zone)


@items_router.post("/{item_id}/links", status_code=201)
def add_link(request: Request, item_id: UUID, data: LinkCreate) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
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
        return item_present(conn, owned_item(conn, item_id), zone_of(conn))


@items_router.delete("/{item_id}/links/{target_id}")
def remove_link(request: Request, item_id: UUID, target_id: UUID) -> Item:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        owned_item(conn, item_id)
        owned_item(conn, target_id)
        first, second = pair(item_id, target_id)
        conn.execute(
            links.delete().where(
                links.c.user_id == OWNER_ID,
                links.c.from_id == first,
                links.c.to_id == second,
            )
        )
        return item_present(conn, owned_item(conn, item_id), zone_of(conn))
