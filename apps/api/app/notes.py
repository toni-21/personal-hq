"""Owner access to the markdown vault."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from app import auth, database, note_store

path = "/api/notes"
router = APIRouter(prefix=path)


def _ensure_writable() -> None:
    if not note_store.writable():
        raise HTTPException(503, "The notes vault is not writable.")


@router.get("")
def notes(
    request: Request,
    endeavour_id: UUID | None = None,
    item_id: UUID | None = None,
    rollup: bool = False,
    include_archived: bool = False,
) -> note_store.Notes:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        return note_store.Notes(
            vault=note_store.vault(),
            writable=note_store.writable(),
            notes=note_store.list_notes(
                conn,
                endeavour_id=endeavour_id,
                item_id=item_id,
                rollup=rollup,
                include_archived=include_archived,
            ),
        )


@router.get("/{note_id}")
def note(request: Request, note_id: str) -> note_store.NoteDetail:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        try:
            return note_store.note_detail(conn, note_id)
        except ValueError:
            raise HTTPException(404, "Note not found.") from None


@router.post("", status_code=201)
def create(request: Request, data: note_store.CreateNote) -> note_store.NoteDetail:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        _ensure_writable()
        return note_store.create_note(conn, data)


@router.patch("/{note_id}")
def update(
    request: Request, note_id: str, data: note_store.UpdateNote
) -> note_store.NoteDetail:
    with database.engine().begin() as conn:
        auth.require(request, conn)
        _ensure_writable()
        try:
            return note_store.update_note(conn, note_id, data)
        except ValueError:
            raise HTTPException(404, "Note not found.") from None
