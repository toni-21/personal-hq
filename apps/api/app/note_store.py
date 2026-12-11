"""Markdown vault primitives and note read models for the owner's Obsidian vault."""

import base64
import binascii
import hashlib
import os
import re
import tempfile
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)
from sqlalchemy import Connection, RowMapping, select

from app.endeavours import (
    endeavour_items,
    endeavours,
    owned_container,
    owned_item,
)
from app.owner import OWNER_ID

default_dir = "/notes"
default_vault = "PersonalHQNotes"
excerpt_limit = 180
note_folder = "Personal HQ"
title_limit = 120
body_limit = 256 * 1024


class NoteLink(BaseModel):
    kind: Literal["endeavour", "item"]
    id: UUID
    name: str
    missing: bool


class NoteSummary(BaseModel):
    id: str
    path: str
    title: str
    excerpt: str
    modified: str
    tags: list[str]
    endeavour: NoteLink | None
    item: NoteLink | None


class Notes(BaseModel):
    vault: str
    writable: bool
    notes: list[NoteSummary]


class NoteDetail(NoteSummary):
    content: str
    body: str
    etag: str


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def _as_uuid(value: object) -> object:
    return UUID(value) if isinstance(value, str) else value


UuidValue = Annotated[UUID, BeforeValidator(_as_uuid)]
NoteTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=title_limit)
]


def _printable(value: str) -> str:
    if not value.isprintable():
        raise ValueError("Invalid title")
    return value


def _bounded_body(value: str | None) -> str | None:
    if value is not None and len(value.encode("utf-8")) > body_limit:
        raise ValueError("Body is too large.")
    return value


tag_forbidden = frozenset("[],:\n\r")


def _checked_tags(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    for tag in value:
        if any(
            character in tag_forbidden or ord(character) < 32 or ord(character) == 127
            for character in tag
        ):
            raise ValueError("Invalid tag")
    return value


class CreateNote(Strict):
    title: NoteTitle
    body: str = ""
    tags: list[str] = Field(default_factory=list)
    endeavour_id: UuidValue | None = None
    item_id: UuidValue | None = None

    @field_validator("title")
    @classmethod
    def printable(cls, value: str) -> str:
        return _printable(value)

    @field_validator("body")
    @classmethod
    def bounded(cls, value: str) -> str:
        return _bounded_body(value) or ""

    @field_validator("tags")
    @classmethod
    def safe_tags(cls, value: list[str]) -> list[str]:
        return _checked_tags(value) or []


class UpdateNote(Strict):
    title: NoteTitle | None = None
    body: str | None = None
    tags: list[str] | None = None
    endeavour_id: UuidValue | None = None
    item_id: UuidValue | None = None
    expected_etag: str = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def printable(cls, value: str | None) -> str | None:
        return None if value is None else _printable(value)

    @field_validator("body")
    @classmethod
    def bounded(cls, value: str | None) -> str | None:
        return _bounded_body(value)

    @field_validator("tags")
    @classmethod
    def safe_tags(cls, value: list[str] | None) -> list[str] | None:
        return _checked_tags(value)


def root() -> Path:
    return Path(os.getenv("HQ_NOTES_DIR", default_dir)).resolve()


def vault() -> str:
    return os.getenv("HQ_VAULT_NAME", default_vault)


def writable() -> bool:
    base = root()
    return base.is_dir() and os.access(base, os.W_OK)


def split_frontmatter(text: str) -> tuple[list[str], list[str]]:
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for index, line in enumerate(lines[1:], start=1):
            if line.strip() in ("---", "..."):
                return lines[1:index], lines[index + 1 :]
    return [], lines


def _inline_tags(value: str) -> list[str]:
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    return value.split(",")


def frontmatter_value(front: list[str], key: str) -> str | None:
    """Return the raw inline value of a top-level frontmatter key."""
    wanted = key.strip().lower()
    for line in front:
        if line[:1] in (" ", "\t"):
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        head, separator, value = line.partition(":")
        if separator and head.strip().lower() == wanted:
            return value.strip() or None
    return None


def frontmatter_tags(front: list[str]) -> list[str]:
    values: list[str] = []
    inside = False
    for line in front:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = line.partition(":")
        if line[:1] not in (" ", "\t") and separator:
            inside = key.strip().lower() == "tags"
            if inside:
                values.extend(_inline_tags(value))
        elif inside and stripped.startswith("-"):
            values.append(stripped[1:])
    cleaned = [value.strip().strip("'\"") for value in values]
    return [value for value in cleaned if value]


def frontmatter_links(front: list[str]) -> tuple[str | None, str | None]:
    return (
        frontmatter_value(front, "endeavour_id"),
        frontmatter_value(front, "item_id"),
    )


def _trim(lines: list[str]) -> str:
    start = 0
    end = len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return "\n".join(lines[start:end])


image = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
link = re.compile(r"\[([^\]]*)\]\([^)]*\)")
wiki = re.compile(r"\[\[([^\]]*)\]\]")
prefix = re.compile(r"^\s*(?:#{1,6}\s+|>\s*|[-+*]\s+|\d+\.\s+)")
decoration = re.compile(r"[`*_~]+")
atx_closing = re.compile(r"\s+#+\s*$")


def plain(line: str) -> str:
    value = image.sub(r"\1", line)
    value = link.sub(r"\1", value)
    value = wiki.sub(r"\1", value)
    value = prefix.sub("", value)
    value = decoration.sub("", value)
    return " ".join(value.split())


def excerpt(body: list[str]) -> str:
    for line in body:
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        cleaned = plain(value)
        if cleaned:
            return cleaned[:excerpt_limit].rstrip()
    return ""


fence_open = re.compile(r"^(`{3,}|~{3,})(.*)$")


def _atx_title(line: str) -> str | None:
    heading = line.strip()
    if not heading.startswith("# "):
        return None
    return atx_closing.sub("", heading[2:].strip()).strip() or None


def _first_heading(body: list[str]) -> tuple[int, str] | None:
    """Find the first real ATX H1, ignoring lines inside fenced code."""
    fence: str | None = None
    for position, line in enumerate(body):
        matched = fence_open.match(line.strip())
        if fence is None:
            if matched:
                fence = matched.group(1)[0]
                continue
            value = _atx_title(line)
            if value is not None:
                return position, value
        elif matched and matched.group(1)[0] == fence and not matched.group(2).strip():
            fence = None
    return None


def split_document(body: list[str], relative: str) -> tuple[str, str, str]:
    """Split body lines into prefix, first H1 title and remaining text."""
    found = _first_heading(body)
    if found is not None:
        position, value = found
        return _trim(body[:position]), value, _trim(body[position + 1 :])
    return "", PurePosixPath(relative).stem, _trim(body)


def document_body(body: list[str], relative: str) -> tuple[str, str]:
    """Split body lines into the first H1 title and the remaining text."""
    _, title, remaining = split_document(body, relative)
    return title, remaining


def render_document(
    front: list[str], title: str, body: str, *, heading: bool = True, prefix: str = ""
) -> str:
    sections: list[str] = []
    if front:
        sections.append("---\n" + "".join(f"{line}\n" for line in front) + "---")
    if prefix.strip():
        sections.append(prefix.strip("\n"))
    if heading:
        sections.append(f"# {title}")
    if body.strip():
        sections.append(body.strip("\n"))
    if not sections:
        return ""
    return "\n\n".join(sections) + "\n"


def render_note(front: list[str], title: str, body: str) -> str:
    return render_document(front, title, body)


def _entry_key(line: str) -> str | None:
    """Lowercased key of a top-level frontmatter entry line, else None."""
    if line[:1] in (" ", "\t"):
        return None
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    key, separator, _ = line.partition(":")
    if not separator:
        return None
    return key.strip().lower()


def written_frontmatter(
    front: list[str],
    *,
    endeavour_id: str | None,
    item_id: str | None,
    tags: list[str],
    created_at: str | None,
) -> list[str]:
    changes: dict[str, str | None] = {
        "endeavour_id": f"endeavour_id: {endeavour_id}" if endeavour_id else None,
        "item_id": f"item_id: {item_id}" if item_id else None,
        "tags": f"tags: [{', '.join(tags)}]" if tags else None,
        "created_at": f"created_at: {created_at}" if created_at else None,
    }
    return revised_frontmatter(front, changes)


def revised_frontmatter(front: list[str], changes: dict[str, str | None]) -> list[str]:
    """Apply only the requested keys, preserving unknown lines and their order."""
    handled: set[str] = set()
    dropping = False
    result: list[str] = []
    for line in front:
        key = _entry_key(line)
        if key is None:
            if not dropping:
                result.append(line)
            continue
        if key not in changes:
            dropping = False
            result.append(line)
            continue
        dropping = True
        if key in handled:
            continue
        handled.add(key)
        replacement = changes[key]
        if replacement is not None:
            result.append(replacement)
    for key, replacement in changes.items():
        if key not in handled and replacement is not None:
            result.append(replacement)
    return result


def note_slug(title: str) -> str:
    decomposed = unicodedata.normalize("NFKD", title)
    accentless = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    slug = re.sub(r"\W+", "-", accentless.lower()).strip("-")
    return slug or "note"


def unique_path(directory: Path, slug: str) -> Path:
    candidate = directory / f"{slug}.md"
    counter = 2
    while candidate.exists() or candidate.is_symlink():
        candidate = directory / f"{slug}-{counter}.md"
        counter += 1
    return candidate


def atomic_write(path: Path, text: str, *, create: bool) -> None:
    if create and (path.exists() or path.is_symlink()):
        raise FileExistsError(f"Note already exists: {path}")
    descriptor, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def file_etag(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_note_file(path: Path) -> tuple[str, list[str], list[str], str]:
    data = path.read_bytes()
    text = data.decode("utf-8", errors="replace")
    front, body = split_frontmatter(text)
    return text, front, body, file_etag(data)


def scan_markdown(base: Path) -> Iterator[tuple[Path, str]]:
    """Yield (path, posix relative path) for every .md file inside base."""
    base = base.resolve()
    seen: set[Path] = set()

    def walk(current: Path) -> Iterator[tuple[Path, str]]:
        try:
            real = current.resolve()
        except (OSError, RuntimeError):
            return
        if real in seen:
            return
        seen.add(real)
        try:
            with os.scandir(current) as scan:
                entries = sorted(scan, key=lambda entry: entry.name)
        except OSError:
            return
        for entry in entries:
            if entry.name.startswith("."):
                continue
            candidate = Path(entry.path)
            try:
                resolved = candidate.resolve()
            except (OSError, RuntimeError):
                continue
            if not resolved.is_relative_to(base):
                continue
            if any(part.startswith(".") for part in resolved.relative_to(base).parts):
                continue
            try:
                if entry.is_dir(follow_symlinks=True):
                    yield from walk(candidate)
                elif candidate.suffix == ".md" and entry.is_file(follow_symlinks=True):
                    yield candidate, candidate.relative_to(base).as_posix()
            except OSError:
                continue

    yield from walk(base)


def locate(base: Path, relative: str) -> Path:
    """Resolve a safe vault-relative .md path; ValueError when unsafe/absent."""
    pure = PurePosixPath(relative)
    if pure.is_absolute() or "\\" in relative or not pure.parts:
        raise ValueError("Unsafe note path.")
    if any(part in (".", "..") or part.startswith(".") for part in pure.parts):
        raise ValueError("Unsafe note path.")
    if pure.suffix != ".md":
        raise ValueError("Unsafe note path.")
    directory = base.resolve()
    candidate = directory.joinpath(*pure.parts)
    try:
        resolved = candidate.resolve()
    except (OSError, RuntimeError):
        raise ValueError("Note not found.") from None
    if not resolved.is_relative_to(directory) or not resolved.is_file():
        raise ValueError("Note not found.")
    if any(part.startswith(".") for part in resolved.relative_to(directory).parts):
        raise ValueError("Unsafe note path.")
    return resolved


def encode_id(relative: str) -> str:
    return base64.urlsafe_b64encode(relative.encode()).decode().rstrip("=")


def decode_id(note_id: str) -> str | None:
    if not note_id:
        return None
    padded = note_id + "=" * (-len(note_id) % 4)
    try:
        raw = base64.b64decode(padded, altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _stamp(value: float) -> str:
    return datetime.fromtimestamp(value, UTC).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class _Entry:
    source: Path
    relative: str
    text: str
    front: list[str]
    body: list[str]
    etag: str
    modified: float


@dataclass(frozen=True)
class _Resolution:
    endeavour: NoteLink | None
    item: NoteLink | None
    direct: bool
    endeavour_id: UUID | None
    archived: bool


def _entries() -> list[_Entry]:
    entries: list[_Entry] = []
    for source, relative in scan_markdown(root()):
        try:
            text, front, body, etag = read_note_file(source)
            modified = source.stat().st_mtime
        except OSError:
            continue
        entries.append(_Entry(source, relative, text, front, body, etag, modified))
    return entries


def _uuid(value: str | None) -> UUID | None:
    if value is None:
        return None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    try:
        return UUID(value)
    except ValueError:
        return None


def _resolutions(conn: Connection, entries: list[_Entry]) -> list[_Resolution]:
    stored = [
        (
            _uuid(frontmatter_value(entry.front, "endeavour_id")),
            _uuid(frontmatter_value(entry.front, "item_id")),
        )
        for entry in entries
    ]
    item_ids = {item_id for _, item_id in stored if item_id is not None}
    item_rows: dict[UUID, RowMapping] = {
        row["id"]: row
        for row in conn.execute(
            select(
                endeavour_items.c.id,
                endeavour_items.c.name,
                endeavour_items.c.endeavour_id,
                endeavour_items.c.archived_at,
            ).where(
                endeavour_items.c.user_id == OWNER_ID,
                endeavour_items.c.id.in_(item_ids),
            )
        ).mappings()
    }
    endeavour_ids = {endeavour_id for endeavour_id, _ in stored if endeavour_id}
    endeavour_ids.update(row["endeavour_id"] for row in item_rows.values())
    names: dict[UUID, str] = {
        row["id"]: row["name"]
        for row in conn.execute(
            select(endeavours.c.id, endeavours.c.name).where(
                endeavours.c.user_id == OWNER_ID,
                endeavours.c.id.in_(endeavour_ids),
            )
        ).mappings()
    }

    resolutions: list[_Resolution] = []
    for stored_endeavour, stored_item in stored:
        item_row = item_rows.get(stored_item) if stored_item is not None else None
        if item_row is not None:
            effective: UUID | None = item_row["endeavour_id"]
            item = NoteLink(
                kind="item",
                id=item_row["id"],
                name=item_row["name"],
                missing=False,
            )
            direct = False
            archived = item_row["archived_at"] is not None
        elif stored_item is not None:
            effective = stored_endeavour
            item = NoteLink(kind="item", id=stored_item, name="", missing=True)
            direct = True
            archived = False
        else:
            effective = stored_endeavour
            item = None
            direct = True
            archived = False
        if effective is None:
            endeavour = None
        else:
            name = names.get(effective)
            endeavour = NoteLink(
                kind="endeavour",
                id=effective,
                name=name or "",
                missing=name is None,
            )
        resolutions.append(_Resolution(endeavour, item, direct, effective, archived))
    return resolutions


def _summary(entry: _Entry, resolution: _Resolution) -> NoteSummary:
    title, _ = document_body(entry.body, entry.relative)
    return NoteSummary(
        id=encode_id(entry.relative),
        path=entry.relative,
        title=title,
        excerpt=excerpt(entry.body),
        modified=_stamp(entry.modified),
        tags=frontmatter_tags(entry.front),
        endeavour=resolution.endeavour,
        item=resolution.item,
    )


def list_notes(
    conn: Connection,
    *,
    endeavour_id: UUID | None = None,
    item_id: UUID | None = None,
    rollup: bool = False,
    include_archived: bool = False,
) -> list[NoteSummary]:
    entries = _entries()
    resolutions = _resolutions(conn, entries)
    selected: list[tuple[float, str, NoteSummary]] = []
    for entry, resolution in zip(entries, resolutions):
        if item_id is not None:
            if resolution.item is None or resolution.item.id != item_id:
                continue
        elif endeavour_id is not None:
            if resolution.endeavour_id != endeavour_id:
                continue
            if not resolution.direct:
                if not rollup:
                    continue
                if resolution.archived and not include_archived:
                    continue
        selected.append((entry.modified, entry.relative, _summary(entry, resolution)))
    selected.sort(key=lambda row: (-row[0], row[1]))
    return [summary for _, _, summary in selected]


def note_detail(conn: Connection, note_id: str) -> NoteDetail:
    relative = decode_id(note_id)
    if relative is None:
        raise ValueError("Note not found.")
    source = locate(root(), relative)
    try:
        text, front, body, etag = read_note_file(source)
        modified = source.stat().st_mtime
    except OSError:
        raise ValueError("Note not found.") from None
    entry = _Entry(source, relative, text, front, body, etag, modified)
    summary = _summary(entry, _resolutions(conn, [entry])[0])
    _, remaining = document_body(body, relative)
    return NoteDetail(
        id=summary.id,
        path=summary.path,
        title=summary.title,
        excerpt=summary.excerpt,
        modified=summary.modified,
        tags=summary.tags,
        endeavour=summary.endeavour,
        item=summary.item,
        content=text,
        body=remaining,
        etag=etag,
    )


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _clean_tags(tags: list[str]) -> list[str]:
    return [tag.strip() for tag in tags if tag.strip()]


def _tags_line(tags: list[str]) -> str | None:
    values = _clean_tags(tags)
    return f"tags: [{', '.join(values)}]" if values else None


def _has_heading(body: list[str]) -> bool:
    return _first_heading(body) is not None


def _write_target(relative: str) -> Path:
    """Resolve an existing note for writing without following any symlink."""
    source = locate(root(), relative)
    current = root().resolve()
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Unsafe note path.")
    return source


def _note_folder() -> Path:
    """Return the new-note folder, refusing symlinked or escaping paths."""
    base = root()
    folder = base / note_folder
    if folder.is_symlink():
        raise HTTPException(404, "Note not found.")
    folder.mkdir(parents=True, exist_ok=True)
    resolved = folder.resolve()
    if not resolved.is_relative_to(base) or not resolved.is_dir():
        raise HTTPException(404, "Note not found.")
    return resolved


def _create_links(conn: Connection, data: CreateNote) -> tuple[str | None, str | None]:
    if data.item_id is not None:
        item = owned_item(conn, data.item_id)
        if data.endeavour_id is not None and data.endeavour_id != item["endeavour_id"]:
            raise HTTPException(422, "The item does not belong to that Endeavour.")
        return str(item["endeavour_id"]), str(item["id"])
    if data.endeavour_id is not None:
        owned_container(conn, data.endeavour_id)
        return str(data.endeavour_id), None
    return None, None


def _update_links(
    conn: Connection, data: UpdateNote, front: list[str]
) -> tuple[str | None, str | None]:
    current_endeavour, current_item = frontmatter_links(front)
    item_set = "item_id" in data.model_fields_set
    endeavour_set = "endeavour_id" in data.model_fields_set
    if item_set and data.item_id is not None:
        if endeavour_set and data.endeavour_id is None:
            raise HTTPException(422, "An item link needs an Endeavour.")
        item = owned_item(conn, data.item_id)
        if (
            endeavour_set
            and data.endeavour_id is not None
            and data.endeavour_id != item["endeavour_id"]
        ):
            raise HTTPException(422, "The item does not belong to that Endeavour.")
        return str(item["endeavour_id"]), str(item["id"])
    if item_set:
        if endeavour_set:
            if data.endeavour_id is not None:
                owned_container(conn, data.endeavour_id)
                return str(data.endeavour_id), None
            return None, None
        return current_endeavour, None
    if endeavour_set:
        if data.endeavour_id is not None:
            owned_container(conn, data.endeavour_id)
            return str(data.endeavour_id), None
        if current_item is not None:
            raise HTTPException(422, "An item link needs an Endeavour.")
        return None, None
    return current_endeavour, current_item


def create_note(conn: Connection, data: CreateNote) -> NoteDetail:
    endeavour_id, item_id = _create_links(conn, data)
    front = written_frontmatter(
        [],
        endeavour_id=endeavour_id,
        item_id=item_id,
        tags=_clean_tags(data.tags),
        created_at=_now(),
    )
    text = render_note(front, data.title, data.body)
    folder = _note_folder()
    target = unique_path(folder, note_slug(data.title))
    atomic_write(target, text, create=True)
    relative = target.relative_to(root()).as_posix()
    return note_detail(conn, encode_id(relative))


def update_note(conn: Connection, note_id: str, data: UpdateNote) -> NoteDetail:
    relative = decode_id(note_id)
    if relative is None:
        raise ValueError("Note not found.")
    source = _write_target(relative)
    try:
        _, front, body, etag = read_note_file(source)
        prefix, current_title, remaining = split_document(body, relative)
    except OSError:
        raise ValueError("Note not found.") from None
    if data.expected_etag != etag:
        raise HTTPException(409, "This note changed in Obsidian.")
    if not (
        {"title", "body", "tags", "endeavour_id", "item_id"} & data.model_fields_set
    ):
        return note_detail(conn, note_id)
    changes: dict[str, str | None] = {}
    if "tags" in data.model_fields_set:
        if data.tags is None:
            raise HTTPException(422, "Check the supplied fields.")
        changes["tags"] = _tags_line(data.tags)
    if {"endeavour_id", "item_id"} & data.model_fields_set:
        endeavour_id, item_id = _update_links(conn, data, front)
        changes["endeavour_id"] = (
            f"endeavour_id: {endeavour_id}" if endeavour_id else None
        )
        changes["item_id"] = f"item_id: {item_id}" if item_id else None
    if changes:
        front = revised_frontmatter(front, changes)
    title = current_title
    heading = _has_heading(body)
    if "title" in data.model_fields_set:
        if data.title is None:
            raise HTTPException(422, "Check the supplied fields.")
        title = data.title
        heading = True
    if data.body is not None:
        remaining = data.body
    text = render_document(front, title, remaining, heading=heading, prefix=prefix)
    atomic_write(source, text, create=False)
    return note_detail(conn, note_id)
