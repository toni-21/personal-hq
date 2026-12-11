"""
title: Personal HQ
author: Personal HQ
version: 1.0
required_open_webui_version: 0.5.0
description: Read live Personal HQ records, load playbooks, manage plans, generate reports and make confirmed changes.
"""

import json
import os
from typing import Any, Optional

import requests
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        hq_url: str = Field(
            default=os.getenv("HQ_AI_URL", "http://api:8000"),
            description="Personal HQ API base URL inside the Docker network.",
        )
        token: str = Field(
            default=os.getenv("HQ_AI_TOKEN", ""),
            description="The scoped AI token from Personal HQ .env.",
        )
        origin: str = Field(
            default=os.getenv("HQ_WEB_ORIGIN", "http://localhost:3100"),
            description="The trusted Personal HQ origin used by the mutation guard.",
        )

    def __init__(self) -> None:
        self.valves = self.Valves()

    def _call(self, method: str, path: str, data: Optional[dict] = None):
        headers = {
            "Authorization": f"Bearer {self.valves.token}",
            "Origin": self.valves.origin,
            "X-HQ-Request": "1",
            "Content-Type": "application/json",
        }
        response = requests.request(
            method,
            f"{self.valves.hq_url.rstrip('/')}{path}",
            headers=headers,
            json=data,
            timeout=30,
        )
        try:
            body = response.json()
        except ValueError:
            body = {"detail": response.text[:300]}
        if not response.ok:
            raise RuntimeError(
                f"Personal HQ returned {response.status_code}: "
                f"{body.get('detail', body)}"
            )
        return body

    def _json(self, body) -> str:
        return json.dumps(body, ensure_ascii=False)

    def get_tree(self) -> str:
        """Return every Endeavour container and its item tree."""
        return self._json(self._call("GET", "/api/ai/tree"))

    def get_endeavour(self, endeavour_id: str) -> str:
        """Return one Endeavour with its why, review state and items."""
        return self._json(
            self._call("GET", f"/api/ai/endeavours/{endeavour_id}")
        )

    def get_item(self, item_id: str) -> str:
        """Return one item with its parent, children, progress and commitment state."""
        return self._json(self._call("GET", f"/api/ai/items/{item_id}"))

    def search(self, query: str) -> str:
        """Search active Endeavours and items by name."""
        return self._json(self._call("GET", f"/api/ai/search?q={requests.utils.quote(query)}"))

    def due_tasks(self) -> str:
        """List open tasks due today or overdue, with their breadcrumbs."""
        return self._json(self._call("GET", "/api/ai/due"))

    def this_week(self) -> str:
        """Return active commitments with this week's count, target and streak."""
        return self._json(self._call("GET", "/api/ai/week"))

    def get_focus(self) -> str:
        """Return the Endeavour or item the owner selected with Ask AI about this."""
        return self._json(self._call("GET", "/api/ai/focus"))

    def list_playbooks(self) -> str:
        """List short playbooks for recurring workflows. Load one only when it matches."""
        return self._json(self._call("GET", "/api/ai/playbooks"))

    def read_playbook(self, name: str) -> str:
        """Read one playbook after list_playbooks: daily, weekly, planning, research, finance or travel."""
        return self._json(
            self._call(
                "GET",
                f"/api/ai/playbooks/{requests.utils.quote(name, safe='')}",
            )
        )

    def search_notes(self, query: str) -> str:
        """Search notes by title, tags and body."""
        return self._json(
            self._call("GET", f"/api/ai/notes?q={requests.utils.quote(query)}")
        )

    def read_note(self, note_id: str) -> str:
        """Read one note with its body, tags and parent Endeavour or item."""
        return self._json(self._call("GET", f"/api/ai/notes/{note_id}"))

    def get_finance_overview(self, month: Optional[str] = None) -> str:
        """Read the Finance totals and budgets. Finance is read-only; never change it."""
        query = f"?month={requests.utils.quote(month)}" if month else ""
        return self._json(self._call("GET", f"/api/ai/finance/overview{query}"))

    def search_finance_transactions(
        self, query: str = "", month: Optional[str] = None
    ) -> str:
        """Read transactions from the last or selected month. Finance is read-only."""
        params = {"query": query, "limit": 50}
        if month:
            params["month"] = month
        return self._json(
            self._call(
                "GET",
                "/api/ai/finance/transactions?"
                + requests.utils.urlencode(params),
            )
        )

    def list_trips(self) -> str:
        """List trips and social plans with their documents and itineraries."""
        return self._json(self._call("GET", "/api/ai/travel/trips"))

    def create_trip(
        self,
        name: str,
        kind: str = "trip",
        destination: str = "",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        travelers: str = "",
        visa_status: str = "not_needed",
        documents: Optional[list[str]] = None,
        itinerary: Optional[list[dict[str, Any]]] = None,
        notes: str = "",
    ) -> str:
        """Create a trip or social plan. Show the plan and ask the owner first."""
        return self._json(
            self._call(
                "POST",
                "/api/ai/travel/trips",
                {
                    "name": name,
                    "kind": kind,
                    "destination": destination,
                    "start_date": start_date,
                    "end_date": end_date,
                    "travelers": travelers,
                    "visa_status": visa_status,
                    "documents": documents or [],
                    "itinerary": itinerary or [],
                    "notes": notes,
                },
            )
        )

    def update_trip(
        self,
        trip_id: str,
        name: Optional[str] = None,
        kind: Optional[str] = None,
        destination: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        travelers: Optional[str] = None,
        visa_status: Optional[str] = None,
        documents: Optional[list[str]] = None,
        itinerary: Optional[list[dict[str, Any]]] = None,
        notes: Optional[str] = None,
    ) -> str:
        """Edit a plan. Show the change and ask the owner first."""
        data = {
            key: value
            for key, value in {
                "name": name,
                "kind": kind,
                "destination": destination,
                "start_date": start_date,
                "end_date": end_date,
                "travelers": travelers,
                "visa_status": visa_status,
                "documents": documents,
                "itinerary": itinerary,
                "notes": notes,
            }.items()
            if value is not None
        }
        return self._json(
            self._call("PATCH", f"/api/ai/travel/trips/{trip_id}", data)
        )

    def list_reports(self, limit: int = 20) -> str:
        """List recent daily and weekly reports."""
        return self._json(
            self._call("GET", f"/api/ai/reports?limit={max(1, min(limit, 100))}")
        )

    def generate_report(self, kind: str) -> str:
        """Generate a daily or weekly report. Ask the owner before calling."""
        if kind not in ("daily", "weekly"):
            return '{"error":"kind must be daily or weekly"}'
        return self._json(self._call("POST", f"/api/ai/reports/{kind}", {}))

    def create_note(
        self,
        title: str,
        body: str = "",
        tags: Optional[list[str]] = None,
        endeavour_id: Optional[str] = None,
        item_id: Optional[str] = None,
    ) -> str:
        """Create a note. Show the title and body and ask the owner to confirm first."""
        return self._json(
            self._call(
                "POST",
                "/api/ai/notes",
                {
                    "title": title,
                    "body": body,
                    "tags": tags or [],
                    "endeavour_id": endeavour_id,
                    "item_id": item_id,
                },
            )
        )

    def update_note(
        self,
        note_id: str,
        expected_etag: str,
        title: Optional[str] = None,
        body: Optional[str] = None,
        tags: Optional[list[str]] = None,
        endeavour_id: Optional[str] = None,
        item_id: Optional[str] = None,
    ) -> str:
        """Edit a note. Show the change and ask the owner to confirm first."""
        data = {
            key: value
            for key, value in {
                "title": title,
                "body": body,
                "tags": tags,
                "endeavour_id": endeavour_id,
                "item_id": item_id,
            }.items()
            if value is not None
        }
        data["expected_etag"] = expected_etag
        return self._json(self._call("PATCH", f"/api/ai/notes/{note_id}", data))

    def create_endeavour(
        self,
        name: str,
        why: str = "",
        description: str = "",
        colour: str = "#5ab9fc",
        icon: str = "Layers",
        review_cadence: str = "none",
        next_review_on: Optional[str] = None,
    ) -> str:
        """Create an Endeavour container. Ask the owner to confirm first."""
        return self._json(
            self._call(
                "POST",
                "/api/ai/endeavours",
                {
                    "name": name,
                    "why": why,
                    "description": description,
                    "colour": colour,
                    "icon": icon,
                    "review_cadence": review_cadence,
                    "next_review_on": next_review_on,
                },
            )
        )

    def update_endeavour(
        self,
        endeavour_id: str,
        name: Optional[str] = None,
        why: Optional[str] = None,
        description: Optional[str] = None,
        colour: Optional[str] = None,
        icon: Optional[str] = None,
        review_cadence: Optional[str] = None,
        next_review_on: Optional[str] = None,
        status: Optional[str] = None,
    ) -> str:
        """Edit an Endeavour. Send only the fields that change."""
        data = {
            key: value
            for key, value in {
                "name": name,
                "why": why,
                "description": description,
                "colour": colour,
                "icon": icon,
                "review_cadence": review_cadence,
                "next_review_on": next_review_on,
                "status": status,
            }.items()
            if value is not None
        }
        return self._json(
            self._call("PATCH", f"/api/ai/endeavours/{endeavour_id}", data)
        )

    def archive_endeavour(self, endeavour_id: str) -> str:
        """Archive an Endeavour. General cannot be archived."""
        return self._json(
            self._call("POST", f"/api/ai/endeavours/{endeavour_id}/archive")
        )

    def restore_endeavour(self, endeavour_id: str) -> str:
        """Restore an archived Endeavour."""
        return self._json(
            self._call("POST", f"/api/ai/endeavours/{endeavour_id}/restore")
        )

    def create_item(
        self,
        endeavour_id: str,
        kind: str,
        name: str,
        parent_item_id: Optional[str] = None,
        description: str = "",
        status: str = "active",
        priority: int = 0,
        due_at: Optional[str] = None,
        target_at: Optional[str] = None,
        times_per_week: Optional[int] = None,
    ) -> str:
        """Create a goal, project, milestone, task or commitment inside an Endeavour."""
        return self._json(
            self._call(
                "POST",
                "/api/ai/items",
                {
                    "endeavour_id": endeavour_id,
                    "kind": kind,
                    "name": name,
                    "parent_item_id": parent_item_id,
                    "description": description,
                    "status": status,
                    "priority": priority,
                    "due_at": due_at,
                    "target_at": target_at,
                    "times_per_week": times_per_week,
                },
            )
        )

    def update_item(
        self,
        item_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        priority: Optional[int] = None,
        due_at: Optional[str] = None,
        target_at: Optional[str] = None,
        times_per_week: Optional[int] = None,
    ) -> str:
        """Edit an item. Send only the fields that change."""
        data = {
            key: value
            for key, value in {
                "name": name,
                "description": description,
                "status": status,
                "priority": priority,
                "due_at": due_at,
                "target_at": target_at,
                "times_per_week": times_per_week,
            }.items()
            if value is not None
        }
        return self._json(self._call("PATCH", f"/api/ai/items/{item_id}", data))

    def move_item(self, item_id: str, parent_item_id: Optional[str] = None) -> str:
        """Move an item to a valid parent, or to the top level of its Endeavour."""
        return self._json(
            self._call(
                "POST",
                f"/api/ai/items/{item_id}/move",
                {"parent_item_id": parent_item_id},
            )
        )

    def archive_item(self, item_id: str) -> str:
        """Archive an item."""
        return self._json(self._call("POST", f"/api/ai/items/{item_id}/archive"))

    def restore_item(self, item_id: str) -> str:
        """Restore an archived item."""
        return self._json(self._call("POST", f"/api/ai/items/{item_id}/restore"))

    def check_in(self, item_id: str) -> str:
        """Check in to a commitment for the owner's local today."""
        return self._json(self._call("POST", f"/api/ai/items/{item_id}/checkin"))

    def undo_check_in(self, item_id: str) -> str:
        """Undo today's check-in for a commitment."""
        return self._json(self._call("DELETE", f"/api/ai/items/{item_id}/checkin"))

    def link_items(self, item_id: str, target_id: str) -> str:
        """Link two items in both directions."""
        return self._json(
            self._call(
                "POST", f"/api/ai/items/{item_id}/links", {"target_id": target_id}
            )
        )

    def unlink_items(self, item_id: str, target_id: str) -> str:
        """Remove a link between two items."""
        return self._json(
            self._call("DELETE", f"/api/ai/items/{item_id}/links/{target_id}")
        )
