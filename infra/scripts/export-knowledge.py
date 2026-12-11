#!/usr/bin/env python3
"""Export Endeavours and items to Markdown for the Open WebUI knowledge base.

Current snapshots are overwritten. Weekly reviews are kept for 52 weeks.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
DOCKER = shutil.which("docker") or "/usr/local/bin/docker"
OUT = ROOT / "knowledge" / "hq"
WEEKS = OUT / "weeks"
RETAIN_WEEKS = 52


def query(inner: str) -> list[dict]:
    sql = f"SELECT coalesce(json_agg(t), '[]'::json) FROM ({inner}) t;"
    result = subprocess.run(
        [
            DOCKER,
            "compose",
            "--env-file",
            ".env",
            "-f",
            "infra/docker-compose.yml",
            "exec",
            "-T",
            "db",
            "psql",
            "-XAt",
            "-U",
            "hq_migrator",
            "-d",
            "personal_hq",
            "-c",
            sql,
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout.strip() or "[]")


def day(value: str | None, zone: ZoneInfo) -> str | None:
    if not value:
        return None
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return moment.astimezone(zone).date().isoformat()


def markdown_list(items: list[dict], parents: dict[str | None, list[dict]], parent: str | None, depth: int) -> list[str]:
    lines: list[str] = []
    for item in parents.get(parent, []):
        detail = [
            item["kind"],
            item["status"],
            f"priority {item['priority']}" if item.get("priority") else "",
            f"due {item['due'][:10]}" if item.get("due") else "",
            f"target {item['target'][:10]}" if item.get("target") else "",
            f"{item['times_per_week']}/week" if item.get("times_per_week") else "",
        ]
        suffix = " · ".join(part for part in detail if part)
        lines.append(f"{'  ' * depth}- **{item['name']}** — {suffix}")
        lines.extend(markdown_list(items, parents, item["id"], depth + 1))
    return lines


def main() -> None:
    rows = query("SELECT id, name, why, description, review_cadence, next_review_on, status, sort_order, archived_at, is_general FROM endeavours ORDER BY is_general DESC, sort_order, lower(name)")
    items = query("SELECT id, endeavour_id, parent_item_id, kind, name, description, status, priority, due_at, target_at, times_per_week, completed_at, archived_at, created_at, updated_at FROM endeavour_items ORDER BY endeavour_id, sort_order, lower(name)")
    checkins = query("SELECT endeavour_id, completed_on FROM commitment_checkins ORDER BY completed_on")
    zone_name = (query("SELECT timezone FROM owner_account WHERE id=1") or [{"timezone": "UTC"}])[0]["timezone"]
    zone = ZoneInfo(zone_name)
    today = datetime.now(zone).date()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)

    OUT.mkdir(parents=True, exist_ok=True)
    WEEKS.mkdir(parents=True, exist_ok=True)

    for item in items:
        for key in ("due_at", "target_at", "completed_at", "created_at", "updated_at"):
            if item.get(key):
                item[key] = day(item[key], zone)
        item["due"] = item.pop("due_at", None)
        item["target"] = item.pop("target_at", None)
        item["completed"] = item.pop("completed_at", None)
        item["archived"] = bool(item.pop("archived_at", None))

    containers = []
    for row in rows:
        row["archived"] = bool(row.pop("archived_at", None))
        containers.append(row)

    by_container: dict[str, list[dict]] = {}
    for item in items:
        by_container.setdefault(item["endeavour_id"], []).append(item)

    lines = [
        "# Personal HQ — Endeavour tree",
        "",
        f"Generated {datetime.now(zone).strftime('%Y-%m-%d %H:%M %Z')}.",
        "",
    ]
    for container in containers:
        if container["archived"]:
            continue
        lines += [f"## {container['name']}", ""]
        if container["why"]:
            lines += [f"*Why:* {container['why']}", ""]
        if container["description"]:
            lines += [container["description"], ""]
        lines.append(f"*Review:* {container['review_cadence']}" + (f", next {container['next_review_on']}" if container["next_review_on"] else ""))
        lines.append("")
        parents: dict[str | None, list[dict]] = {}
        for item in by_container.get(container["id"], []):
            if not item["archived"]:
                parents.setdefault(item["parent_item_id"], []).append(item)
        tree = markdown_list(items, parents, None, 0)
        lines += tree or ["- No items yet."]
        lines.append("")

    archived = [row["name"] for row in containers if row["archived"]]
    if archived:
        lines += ["## Archived", "", *[f"- {name}" for name in archived], ""]

    (OUT / "tree.md").write_text("\n".join(lines))

    open_tasks = [
        item
        for item in items
        if item["kind"] == "task" and not item["archived"] and item["status"] != "done"
    ]
    open_tasks.sort(key=lambda item: (item.get("due") or "9999-12-31", item["name"].lower()))
    done_tasks = [
        item
        for item in items
        if item["kind"] == "task" and not item["archived"] and item["status"] == "done"
    ]
    done_tasks.sort(key=lambda item: item.get("completed") or "", reverse=True)
    task_lines = ["# Personal HQ — tasks", "", f"Generated {today.isoformat()}.", "", "## Open", ""]
    task_lines += [f"- **{item['name']}** — {item.get('due') or 'no due date'} · {item['status']}" for item in open_tasks] or ["- None."]
    task_lines += ["", "## Recently completed", ""]
    task_lines += [f"- **{item['name']}** — {item.get('completed') or 'unknown date'}" for item in done_tasks[:30]] or ["- None."]
    (OUT / "tasks.md").write_text("\n".join(task_lines) + "\n")

    commitments = [
        item
        for item in items
        if item["kind"] == "commitment" and not item["archived"] and item["status"] == "active"
    ]
    checkin_by_item: dict[str, list[str]] = {}
    for row in checkins:
        checkin_by_item.setdefault(row["endeavour_id"], []).append(row["completed_on"])
    commit_lines = ["# Personal HQ — commitments", "", f"Week of {week_start.isoformat()} to {week_end.isoformat()}.", ""]
    for item in commitments:
        dates = checkin_by_item.get(item["id"], [])
        this_week = [value for value in dates if week_start.isoformat() <= value <= week_end.isoformat()]
        recent = []
        for offset in range(3, -1, -1):
            start = week_start - timedelta(days=7 * offset)
            end = start + timedelta(days=6)
            count = sum(1 for value in dates if start.isoformat() <= value <= end.isoformat())
            recent.append(f"{start.strftime('%d %b')}: {count}/{item['times_per_week']}")
        commit_lines += [
            f"## {item['name']}",
            "",
            f"Target {item['times_per_week']} per week. This week: {len(this_week)} "
            f"({', '.join(this_week) if this_week else 'none'}).",
            "",
            "Last four weeks: " + " · ".join(recent),
            "",
        ]
    if not commitments:
        commit_lines += ["No active commitments.", ""]
    (OUT / "commitments.md").write_text("\n".join(commit_lines) + "\n")

    monday = week_start
    completed_this_week = [
        item
        for item in done_tasks
        if item.get("completed") and item["completed"] >= monday.isoformat() and item["completed"] <= week_end.isoformat()
    ]
    week_lines = [
        f"# Week {monday.isocalendar().week}, {monday.year}",
        "",
        f"{monday.isoformat()} to {week_end.isoformat()}.",
        "",
        "## Completed tasks",
        "",
        *[f"- {item['name']} ({item['completed']})" for item in completed_this_week],
        "",
        "## Check-ins",
        "",
        *[
            f"- {item['name']}: {len([value for value in checkin_by_item.get(item['id'], []) if monday.isoformat() <= value <= week_end.isoformat()])}/{item['times_per_week']}"
            for item in commitments
        ],
        "",
        "## Due and overdue",
        "",
        *[f"- {item['name']} ({item.get('due') or 'no date'})" for item in open_tasks if item.get("due") and item["due"] <= week_end.isoformat()],
        "",
    ]
    week_file = WEEKS / f"{monday.isocalendar().year}-W{monday.isocalendar().week:02d}.md"
    week_file.write_text("\n".join(week_lines))

    for old in sorted(WEEKS.glob("*.md"))[:-RETAIN_WEEKS]:
        old.unlink()

    print(f"Wrote {OUT} (week {week_file.name})")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f"Database export failed: {error.stderr.strip()}")
