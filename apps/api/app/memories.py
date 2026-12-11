"""Owner-facing access to the memories stored by Open WebUI."""

import json
import os
import urllib.error
import urllib.request
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from app import auth, database

router = APIRouter(prefix="/api/memories")
MemoryType = Literal["user", "context"]


class MemoryAdd(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    type: MemoryType = "context"
    path: str | None = Field(default=None, max_length=200)


class MemoryEdit(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    type: MemoryType | None = None
    path: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def require_a_field(self) -> "MemoryEdit":
        if not self.model_fields_set:
            raise ValueError("At least one field is required.")
        return self


def _require(request: Request) -> None:
    with database.engine().begin() as conn:
        auth.require(request, conn)


def _upstream(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    base = os.getenv("OPEN_WEBUI_URL", "http://open-webui:8080").rstrip("/")
    key = os.getenv("OPEN_WEBUI_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "Open WebUI memory is unavailable.")
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        f"{base}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = response.read()
            return json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise HTTPException(404, "Memory not found.") from None
        raise HTTPException(502, "Open WebUI rejected the memory request.") from None
    except (urllib.error.URLError, OSError, TypeError, ValueError):
        raise HTTPException(503, "Open WebUI memory is unavailable.") from None


def _rows(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise HTTPException(502, "Open WebUI returned an unexpected memory list.")
    return value


def _row(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise HTTPException(502, "Open WebUI returned an unexpected memory.")
    return value


@router.get("")
def list_memories(request: Request) -> list[dict[str, Any]]:
    _require(request)
    return _rows(_upstream("GET", "/api/v1/memories/"))


@router.post("", status_code=201)
def add_memory(request: Request, data: MemoryAdd) -> dict[str, Any]:
    _require(request)
    return _row(_upstream("POST", "/api/v1/memories/add", data.model_dump()))


@router.patch("/{memory_id}")
def update_memory(
    memory_id: UUID, request: Request, data: MemoryEdit
) -> dict[str, Any]:
    _require(request)
    return _row(
        _upstream(
            "POST",
            f"/api/v1/memories/{memory_id}/update",
            data.model_dump(exclude_unset=True),
        )
    )


@router.delete("/{memory_id}")
def delete_memory(memory_id: UUID, request: Request) -> dict[str, bool]:
    _require(request)
    _upstream("DELETE", f"/api/v1/memories/{memory_id}")
    return {"deleted": True}
