/**
 * The note API shapes behind /api/notes. This module is type-only: it
 * declares contracts for consumers and emits no runtime code.
 */

/** A resolved link from a note to an Endeavour or an item. */
export type NoteLink = {
  kind: "endeavour" | "item";
  id: string;
  name: string;
  /** True when the linked record no longer exists. */
  missing: boolean;
};

/** One note as listed by the index endpoint. */
export type NoteSummary = {
  id: string;
  path: string;
  title: string;
  excerpt: string;
  modified: string;
  tags: string[];
  endeavour: NoteLink | null;
  item: NoteLink | null;
};

/** The index response: vault facts plus every summary. */
export type Notes = {
  vault: string;
  writable: boolean;
  notes: NoteSummary[];
};

/** A single note with its rendered and raw bodies plus the edit token. */
export type NoteDetail = NoteSummary & {
  content: string;
  body: string;
  etag: string;
};
