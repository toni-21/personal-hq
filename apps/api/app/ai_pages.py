"""Read/write AI tools for Finance, Travel and Reports.

Finance is deliberately read-only. Travel plan changes and report generation
are writes and must be confirmed by the owner in the assistant conversation.
"""

from datetime import date
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import (
    BaseModel,
    Field,
    ValidationInfo,
    field_validator,
)
from sqlalchemy import desc, func, select

from app import ai, database, finance_ledger, reports, travel
from app.owner import OWNER_ID

router = APIRouter(prefix="/api/ai", dependencies=[Depends(ai.require_ai)])


@router.get("/finance/overview")
def finance_overview(month: str | None = None) -> dict[str, Any]:
    with database.engine().begin() as conn:
        return finance_ledger.overview(conn, month)


@router.get("/finance/transactions")
def finance_transactions(
    month: str | None = None,
    query: str = Query(default="", max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    with database.engine().begin() as conn:
        result = finance_ledger.ledger(conn, month, limit=200)
    term = query.strip().lower()
    rows = result["rows"]
    if term:
        rows = [
            row
            for row in rows
            if term
            in " ".join(
                [
                    row["merchant"],
                    row["category"],
                    row["reference"],
                    row["account_name"],
                    row["kind"],
                    row["status"],
                ]
            ).lower()
        ]
    return {"month": result["month"], "rows": rows[:limit], "total": len(rows)}


class AiItinerary(BaseModel):
    day: str = Field(default="", max_length=40)
    title: str = Field(min_length=1, max_length=120)
    note: str = Field(default="", max_length=500)


class AiTripCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    destination: str = Field(default="", max_length=160)
    start_date: date | None = None
    end_date: date | None = None
    kind: travel.TripKind = "trip"
    travelers: str = Field(default="", max_length=160)
    visa_status: travel.VisaStatus = "not_needed"
    documents: list[str] = Field(default_factory=list)
    itinerary: list[AiItinerary] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)

    @field_validator("end_date")
    @classmethod
    def valid_dates(cls, value: date | None, info: ValidationInfo) -> date | None:
        start = info.data.get("start_date")
        if value and isinstance(start, date) and value < start:
            raise ValueError("end_date must be on or after start_date.")
        return value


class AiTripEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    destination: str | None = Field(default=None, max_length=160)
    start_date: date | None = None
    end_date: date | None = None
    kind: travel.TripKind | None = None
    travelers: str | None = Field(default=None, max_length=160)
    visa_status: travel.VisaStatus | None = None
    documents: list[str] | None = None
    itinerary: list[AiItinerary] | None = None
    notes: str | None = Field(default=None, max_length=2000)


def _checklist(labels: list[str]) -> list[dict[str, Any]]:
    return [
        {"id": str(uuid4()), "label": label[:120], "done": False}
        for label in labels
        if label.strip()
    ]


def _itinerary(items: list[AiItinerary]) -> list[dict[str, Any]]:
    return [
        {
            "id": str(uuid4()),
            "day": item.day,
            "title": item.title,
            "note": item.note,
        }
        for item in items
    ]


@router.get("/travel/trips")
def travel_trips() -> list[dict[str, Any]]:
    with database.engine().begin() as conn:
        rows = (
            conn.execute(
                select(travel.trips)
                .where(travel.trips.c.user_id == OWNER_ID)
                .order_by(
                    travel.trips.c.start_date.desc().nulls_last(),
                    func.lower(travel.trips.c.name),
                )
            )
            .mappings()
            .all()
        )
    return [travel._trip(row) for row in rows]


@router.post("/travel/trips", status_code=201)
def create_travel_trip(data: AiTripCreate) -> dict[str, Any]:
    documents = _checklist(data.documents) or travel.default_documents(data.kind)
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                travel.trips.insert()
                .values(
                    user_id=OWNER_ID,
                    name=data.name.strip(),
                    destination=data.destination.strip(),
                    start_date=data.start_date,
                    end_date=data.end_date,
                    status="planned",
                    kind=data.kind,
                    travelers=data.travelers.strip(),
                    visa_status=data.visa_status,
                    documents=documents,
                    itinerary=_itinerary(data.itinerary),
                    notes=data.notes,
                )
                .returning(travel.trips)
            )
            .mappings()
            .one()
        )
    return travel._trip(row)


@router.patch("/travel/trips/{trip_id}")
def update_travel_trip(trip_id: UUID, data: AiTripEdit) -> dict[str, Any]:
    values = data.model_dump(exclude_unset=True)
    if "documents" in values and values["documents"] is not None:
        values["documents"] = _checklist(values["documents"])
    if "itinerary" in values and values["itinerary"] is not None:
        values["itinerary"] = _itinerary(
            [AiItinerary.model_validate(item) for item in values["itinerary"]]
        )
    with database.engine().begin() as conn:
        row = (
            conn.execute(
                travel.trips.update()
                .where(
                    travel.trips.c.id == trip_id,
                    travel.trips.c.user_id == OWNER_ID,
                )
                .values(**values, updated_at=func.now())
                .returning(travel.trips)
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise HTTPException(404, "Travel plan not found.")
    return travel._trip(row)


@router.get("/reports")
def list_reports(limit: int = Query(default=20, ge=1, le=100)) -> list[dict[str, Any]]:
    with database.engine().begin() as conn:
        rows = (
            conn.execute(
                select(reports.reports)
                .where(reports.reports.c.user_id == OWNER_ID)
                .order_by(desc(reports.reports.c.created_at))
                .limit(limit)
            )
            .mappings()
            .all()
        )
    return [reports._report_view(row) for row in rows]


@router.post("/reports/{kind}", status_code=201)
def generate_report(kind: Literal["daily", "weekly"]) -> dict[str, Any]:
    return reports._generate(database.engine, kind)
