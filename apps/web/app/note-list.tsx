"use client";
import { Plus } from "lucide-react";

import type { Endeavour, Item } from "./endeavours";
import { noteParentLabel } from "./note-helpers.mjs";
import type { NoteSummary } from "./note-types";

/** A short, stable modified date for list rows. */
function modifiedLabel(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

/** Whether a note's linked parent is currently archived. */
function linkedArchived(
  note: NoteSummary,
  containers: Endeavour[],
  items: Item[],
) {
  if (note.item && !note.item.missing) {
    const item = items.find((entry) => entry.id === note.item?.id);
    if (item?.archived) return true;
  }
  if (note.endeavour && !note.endeavour.missing) {
    const container = containers.find(
      (entry) => entry.id === note.endeavour?.id,
    );
    if (container?.archived) return true;
  }
  return false;
}

/**
 * Rows for notes surfaced inside an Endeavour or item. Grouping and
 * headings belong to the calling detail section; this component only
 * presents one note at a time.
 */
export function NoteList({
  notes,
  containers,
  items,
  showArchived,
  onOpenNote,
  onNewNote,
}: {
  notes: NoteSummary[];
  containers: Endeavour[];
  items: Item[];
  showArchived: boolean;
  onOpenNote: (id: string) => void;
  onNewNote?: () => void;
}) {
  if (!notes.length) {
    return (
      <p className="note-list-empty">
        No notes yet.
        {onNewNote ? (
          <button type="button" onClick={onNewNote}>
            <Plus aria-hidden="true" />
            Add note
          </button>
        ) : null}
      </p>
    );
  }
  return (
    <div className="note-list">
      {notes.map((note) => {
        const parent = noteParentLabel(note);
        const archived = showArchived
          ? linkedArchived(note, containers, items)
          : false;
        return (
          <button
            type="button"
            key={note.id}
            className="note-row note-list-row"
            onClick={() => onOpenNote(note.id)}
          >
            <span className="note-row-head">
              <b>{note.title}</b>
              <time dateTime={note.modified}>
                {modifiedLabel(note.modified)}
              </time>
            </span>
            <span className="note-list-parent">
              {parent}
              {archived ? " · Archived" : ""}
            </span>
            {note.tags.length ? (
              <span className="note-tags">
                {note.tags.map((tag) => (
                  <span key={tag}>{tag}</span>
                ))}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
