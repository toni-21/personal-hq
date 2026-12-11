"""Trips and places."""

from datetime import UTC, date, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import (
    BaseModel,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)
from sqlalchemy import (
    JSON,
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
TripKind = Literal["trip", "social"]
VisaStatus = Literal["not_needed", "not_started", "submitted", "approved"]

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
    Column("kind", String(16), nullable=False, default="trip"),
    Column("travelers", String(160), nullable=False, default=""),
    Column("visa_status", String(16), nullable=False, default="not_needed"),
    Column("documents", JSON, nullable=False, default=list),
    Column("itinerary", JSON, nullable=False, default=list),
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
        "kind": row["kind"],
        "travelers": row["travelers"],
        "visa_status": row["visa_status"],
        "documents": row["documents"] or [],
        "itinerary": row["itinerary"] or [],
        "notes": row["notes"],
        "updated_at": auth.utc(row["updated_at"]).isoformat(),
    }


class ChecklistItem(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=1, max_length=120)
    done: bool = False


class ItineraryItem(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    day: str = Field(default="", max_length=40)
    title: str = Field(min_length=1, max_length=120)
    note: str = Field(default="", max_length=500)


def default_documents(kind: TripKind) -> list[dict[str, Any]]:
    labels = (
        [
            "Passport validity",
            "Visa and entry rules",
            "Travel insurance",
            "Bookings",
            "Tickets and transport",
        ]
        if kind == "trip"
        else ["Venue", "Guest list", "Food and drinks", "Playlist and photos"]
    )
    return [{"id": str(uuid4()), "label": label, "done": False} for label in labels]


class TripCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    destination: str = Field(default="", max_length=160)
    start_date: date | None = None
    end_date: date | None = None
    status: TripStatus = "planned"
    kind: TripKind = "trip"
    travelers: str = Field(default="", max_length=160)
    visa_status: VisaStatus = "not_needed"
    documents: list[ChecklistItem] = Field(default_factory=list)
    itinerary: list[ItineraryItem] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)

    @field_validator("end_date")
    @classmethod
    def valid_dates(cls, value: date | None, info: ValidationInfo) -> date | None:
        start = info.data.get("start_date")
        if value and isinstance(start, date) and value < start:
            raise ValueError("end_date must be on or after start_date.")
        return value


class TripEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    destination: str | None = Field(default=None, max_length=160)
    start_date: date | None = None
    end_date: date | None = None
    status: TripStatus | None = None
    kind: TripKind | None = None
    travelers: str | None = Field(default=None, max_length=160)
    visa_status: VisaStatus | None = None
    documents: list[ChecklistItem] | None = None
    itinerary: list[ItineraryItem] | None = None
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
                    kind=data.kind,
                    travelers=data.travelers,
                    visa_status=data.visa_status,
                    documents=[item.model_dump() for item in (data.documents or [])]
                    or default_documents(data.kind),
                    itinerary=[item.model_dump() for item in data.itinerary],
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
        values = data.model_dump(exclude_unset=True)
        if values.get("documents") is not None:
            values["documents"] = [
                item.model_dump() if hasattr(item, "model_dump") else item
                for item in values["documents"]
            ]
        if values.get("itinerary") is not None:
            values["itinerary"] = [
                item.model_dump() if hasattr(item, "model_dump") else item
                for item in values["itinerary"]
            ]
        row = (
            conn.execute(
                trips.update()
                .where(trips.c.id == trip_id, trips.c.user_id == OWNER_ID)
                .values(**values, updated_at=datetime.now(UTC))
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
