"""Curated operator playbooks, loaded on demand by the AI workspace.

The playbooks are plain Markdown in the repository. The index is small and
cheap to keep in context; the body is fetched only when a task matches.
This is the Personal HQ version of progressive-disclosure agent skills.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app import ai

router = APIRouter(prefix="/api/ai", dependencies=[Depends(ai.require_ai)])


def _default_dir() -> Path:
    configured = os.getenv("HQ_PLAYBOOKS_DIR")
    if configured:
        return Path(configured)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "integrations/openwebui/playbooks"
        if candidate.is_dir():
            return candidate
    return Path("/playbooks")


DEFAULT_DIR = _default_dir()
SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")
BODY_LIMIT = 64 * 1024


class PlaybookSummary(BaseModel):
    name: str
    title: str
    description: str


class Playbook(PlaybookSummary):
    content: str


def directory() -> Path:
    return Path(os.getenv("HQ_PLAYBOOKS_DIR", str(DEFAULT_DIR))).resolve()


def _frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Read the small YAML-like header we use, without adding a YAML dependency."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end < 0:
        return {}, text
    values: dict[str, str] = {}
    for line in text[4:end].splitlines():
        key, separator, value = line.partition(":")
        if separator:
            values[key.strip().lower()] = value.strip().strip("'\"")
    return values, text[end + 4 :].lstrip("\n")


def _read(path: Path) -> Playbook:
    raw = path.read_text(encoding="utf-8")
    header, content = _frontmatter(raw)
    title = header.get("title") or next(
        (
            line.removeprefix("#").strip()
            for line in content.splitlines()
            if line.startswith("# ")
        ),
        path.stem.replace("-", " ").title(),
    )
    return Playbook(
        name=path.stem,
        title=title,
        description=header.get("description", "").strip(),
        content=content.strip() + "\n",
    )


@router.get("/playbooks")
def index() -> list[PlaybookSummary]:
    base = directory()
    if not base.is_dir():
        return []
    rows = []
    for path in sorted(base.glob("*.md")):
        if path.name == "README.md" or not SAFE_NAME.fullmatch(path.stem):
            continue
        if path.stat().st_size > BODY_LIMIT:
            continue
        playbook = _read(path)
        rows.append(
            PlaybookSummary(
                name=playbook.name,
                title=playbook.title,
                description=playbook.description,
            )
        )
    return sorted(rows, key=lambda row: row.title.lower())


@router.get("/playbooks/{name}")
def read(name: str) -> Playbook:
    if not SAFE_NAME.fullmatch(name):
        raise HTTPException(404, "Playbook not found.")
    path = directory() / f"{name}.md"
    if not path.is_file() or path.stat().st_size > BODY_LIMIT:
        raise HTTPException(404, "Playbook not found.")
    try:
        return _read(path)
    except (OSError, UnicodeError):
        raise HTTPException(503, "Playbook unavailable.") from None
