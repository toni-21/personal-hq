"""Trips and places."""

from datetime import UTC, date, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    Uuid,
    func,
    select,
)

from app import auth, database
from app.owner import OWNER_ID, metadata

stamp = DateTime(timezone=True)
TripStatus = Literal["planned", "active", "done"]

trips = Table(
    "trips",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("name", String(100), nullable=False),
    Column("destination", String(160), nullable=False, default=""),
    Column("start_date", Date),
    Column("end_date", Date),
    Column("status", String(16), nullable=False, default="planned"),
    Column("notes", Text, nullable=False, default=""),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)
Index("trips_user_start_idx", trips.c.user_id, trips.c.start_date.desc())


def _require(request: Request) -> None:
    with database.engine().begin() as conn:
        auth.require(request, conn)


def _trip(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "destination": row["destination"],
        "start_date": row["start_date"].isoformat() if row["start_date"] else None,
        "end_date": row["end_date"].isoformat() if row["end_date"] else None,
        "status": row["status"],
        "notes": row["notes"],
        "updated_at": auth.utc(row["updated_at"]).isoformat(),
    }


class TripCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    destination: str = Field(default="", max_length=160)
    start_date: date | None = None
    end_date: date | None = None
    status: TripStatus = "planned"
    notes: str = Field(default="", max_length=2000)


class TripEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    destination: str | None = Field(default=None, max_length=160)
    start_date: date | None = None
    end_date: date | None = None
    status: TripStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_a_field(self) -> "TripEdit":
        if not self.model_fields_set:
            raise ValueError("At least one field is required.")
        return self


router = APIRouter(prefix="/api/travel")


@router.get("/trips")
def list_trips(request: Request) -> list[dict[str, Any]]:
    _require(request)
    with database.engine().begin() as conn:
        rows = (
            conn.execute(
                select(trips)
                .where(trips.c.user_id == OWNER_ID)
                .order_by(
                    trips.c.start_date.desc().nulls_last(), func.lower(trips.c.name)
                )
            )
            .mappings()
            .all()
        )
    return [_trip(row) for row in rows]


@router.post("/trips", status_code=201)
def create_trip(request: Request, data: TripCreate) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                trips.insert()
                .values(
                    user_id=OWNER_ID,
                    name=data.name.strip(),
                    destination=data.destination.strip(),
                    start_date=data.start_date,
                    end_date=data.end_date,
                    status=data.status,
                    notes=data.notes,
                )
                .returning(trips)
            )
            .mappings()
            .one()
        )
    return _trip(row)


@router.patch("/trips/{trip_id}")
def update_trip(trip_id: UUID, request: Request, data: TripEdit) -> dict[str, Any]:
    _require(request)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                trips.update()
                .where(trips.c.id == trip_id, trips.c.user_id == OWNER_ID)
                .values(
                    **data.model_dump(exclude_unset=True), updated_at=datetime.now(UTC)
                )
                .returning(trips)
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise HTTPException(404, "Trip not found.")
    return _trip(row)


@router.delete("/trips/{trip_id}")
def delete_trip(trip_id: UUID, request: Request) -> dict[str, bool]:
    _require(request)
    with database.engine().begin() as conn:
        deleted = conn.execute(
            trips.delete().where(trips.c.id == trip_id, trips.c.user_id == OWNER_ID)
        ).rowcount
    if not deleted:
        raise HTTPException(404, "Trip not found.")
    return {"deleted": True}
