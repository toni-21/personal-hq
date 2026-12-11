"use client";
import { ExternalLink, Pencil, Plus, RefreshCw, Search, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

import type { Endeavour, Item } from "./endeavours";
import { FolioArt } from "./illustrations";
import {
  attachKey,
  attachOptions,
  attachSelection,
  matchesNote,
  noteEditPayload,
} from "./note-helpers.mjs";
import type { NoteDetail, NoteLink, NoteSummary, Notes } from "./note-types";

type Reload = () => Promise<void>;

type AttachOption = {
  label: string;
  endeavourId: string | null;
  itemId: string | null;
};

export type NotePreset = {
  endeavourId: string | null;
  itemId: string | null;
};

/** Load the vault index and the owner's write permission. */
export function useNotes() {
  const [data, setData] = useState<Notes | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const generation = useRef(0);
  const load = useCallback(async () => {
    const id = ++generation.current;
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/notes", {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      });
      if (!response.ok) throw new Error();
      const result = (await response.json()) as Notes;
      if (
        !Array.isArray(result.notes) ||
        typeof result.vault !== "string" ||
        typeof result.writable !== "boolean"
      )
        throw new Error();
      if (id !== generation.current) return;
      setData({
        vault: result.vault,
        writable: result.writable,
        notes: result.notes,
      });
    } catch {
      if (id !== generation.current) return;
      setData(null);
      setError(
        "Notes are unavailable. Check that the local services are running and try again.",
      );
    } finally {
      if (id === generation.current) setLoading(false);
    }
  }, []);
  useEffect(() => {
    void load();
    return () => {
      generation.current += 1;
    };
  }, [load]);
  return { data, error, loading, reload: load };
}

function modifiedLabel(value: string, locale: string, timezone: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  try {
    return new Intl.DateTimeFormat(locale, {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: timezone,
    }).format(date);
  } catch {
    return new Intl.DateTimeFormat(locale, {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    }).format(date);
  }
}

function obsidianLink(vault: string, path: string) {
  return `obsidian://open?vault=${encodeURIComponent(vault)}&file=${encodeURIComponent(path)}`;
}

function detailOptionKey(detail: NoteDetail) {
  return attachKey({
    endeavourId: detail.endeavour?.id ?? null,
    itemId: detail.item?.id ?? null,
  });
}

function presetOptionKey(preset: NotePreset | null) {
  return attachKey({
    endeavourId: preset?.endeavourId ?? null,
    itemId: preset?.itemId ?? null,
  });
}

function errorMessage(result: unknown, fallback: string) {
  const detail =
    result && typeof result === "object" && "detail" in result
      ? (result as { detail?: unknown }).detail
      : undefined;
  return typeof detail === "string" ? detail : fallback;
}

function hasTag(note: NoteSummary, tag: string) {
  return note.tags.some((value) => value.trim().toLowerCase() === tag);
}

function noteEndeavourId(note: NoteSummary, items: Item[]) {
  if (note.endeavour) return note.endeavour.id;
  if (note.item) {
    return (
      items.find((item) => item.id === note.item?.id)?.endeavour_id ?? null
    );
  }
  return null;
}

function TagField({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  const tags = value
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);
  function toggle(tag: string) {
    const next = tags.some((item) => item.toLowerCase() === tag)
      ? tags.filter((item) => item.toLowerCase() !== tag)
      : [...tags, tag];
    onChange(next.join(", "));
  }
  return (
    <label>
      Tags
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="comma-separated, e.g. learning, research"
      />
      <span className="tag-suggestions">
        {["learning", "research"].map((tag) => (
          <button
            key={tag}
            type="button"
            aria-pressed={tags.some((item) => item.toLowerCase() === tag)}
            onClick={() => toggle(tag)}
          >
            {tag}
          </button>
        ))}
      </span>
    </label>
  );
}

function TitleField({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label>
      Title
      <input
        value={value}
        maxLength={120}
        required
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

function AttachField({
  options,
  value,
  onChange,
}: {
  options: AttachOption[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label>
      Attach to
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={attachKey(option)} value={attachKey(option)}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

/** The edit form for one open note. Sends links only when the attachment changed. */
function NoteEditor({
  detail,
  containers,
  items,
  onSaved,
  onReload,
  onCancel,
}: {
  detail: NoteDetail;
  containers: Endeavour[];
  items: Item[];
  onSaved: (detail: NoteDetail) => void;
  onReload: () => void;
  onCancel: () => void;
}) {
  const options = useMemo(
    () => attachOptions(containers, items) as AttachOption[],
    [containers, items],
  );
  const detailKey = useMemo(() => detailOptionKey(detail), [detail]);
  const [title, setTitle] = useState(detail.title);
  const [body, setBody] = useState(detail.body);
  const [tags, setTags] = useState(detail.tags.join(", "));
  const [target, setTarget] = useState(() =>
    attachKey(attachSelection(options, "", detailKey, false)),
  );
  const [attachTouched, setAttachTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);

  useEffect(() => {
    if (attachTouched) return;
    setTarget(attachKey(attachSelection(options, "", detailKey, false)));
  }, [options, detailKey, attachTouched]);

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = title.trim();
    if (!name) {
      setError("Give the note a title.");
      return;
    }
    const nextTags = tags
      .split(",")
      .map((tag) => tag.trim())
      .filter(Boolean);
    const option = attachSelection(options, target, detailKey, attachTouched);
    const payload = noteEditPayload(
      detail,
      { title: name, body, tags: nextTags },
      option,
      attachTouched,
    );
    if (Object.keys(payload).length === 1) {
      onCancel();
      return;
    }
    setBusy(true);
    setError("");
    setConflict(false);
    try {
      const response = await fetch(
        `/api/notes/${encodeURIComponent(detail.id)}`,
        {
          method: "PATCH",
          cache: "no-store",
          signal: AbortSignal.timeout(15000),
          headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
          body: JSON.stringify(payload),
        },
      );
      const result = await response.json().catch(() => ({}));
      if (response.status === 409) {
        setConflict(true);
        return;
      }
      if (!response.ok) {
        setError(
          errorMessage(
            result,
            "The note could not be saved. Check the fields and try again.",
          ),
        );
        return;
      }
      const saved = result as NoteDetail;
      if (typeof saved.id !== "string" || typeof saved.body !== "string")
        throw new Error();
      onSaved(saved);
    } catch {
      setError(
        "The note could not be saved. Check the local services and try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="note-editor" onSubmit={save}>
      <TitleField value={title} onChange={setTitle} />
      <label>
        Body
        <textarea
          value={body}
          onChange={(event) => setBody(event.target.value)}
          placeholder="Write in Markdown…"
        />
      </label>
      <TagField value={tags} onChange={setTags} />
      <AttachField
        options={options}
        value={target}
        onChange={(value) => {
          setAttachTouched(true);
          setTarget(value);
        }}
      />
      {error ? <p role="alert">{error}</p> : null}
      {conflict ? (
        <div className="note-conflict" role="alert">
          <p>This note changed in Obsidian. Reload before saving.</p>
          <button type="button" onClick={onReload}>
            <RefreshCw aria-hidden="true" />
            Reload
          </button>
        </div>
      ) : null}
      <div className="actions">
        <button className="primary" type="submit" disabled={busy || conflict}>
          {busy ? "Saving…" : "Save note"}
        </button>
        <button type="button" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

/** Modal composer for a new note, optionally preset to a parent. */
export function NoteComposer({
  open,
  preset,
  containers,
  items,
  vault,
  onClose,
  onCreated,
}: {
  open: boolean;
  preset: NotePreset | null;
  containers: Endeavour[];
  items: Item[];
  vault: string;
  onClose: () => void;
  onCreated: (id: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const wasOpen = useRef(false);
  const options = useMemo(
    () => attachOptions(containers, items) as AttachOption[],
    [containers, items],
  );
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [tags, setTags] = useState("");
  const presetKey = presetOptionKey(preset);
  const [target, setTarget] = useState(presetKey);
  const [attachTouched, setAttachTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (open) {
      if (!element.open) element.showModal();
      requestAnimationFrame(() =>
        element.querySelector<HTMLInputElement>("input")?.focus(),
      );
    } else if (element.open) {
      element.close();
    }
  }, [open]);

  useEffect(() => {
    if (open && !wasOpen.current) {
      setTitle("");
      setBody("");
      setTags("");
      setError("");
      setTarget(presetKey);
      setAttachTouched(false);
    }
    wasOpen.current = open;
  }, [open, presetKey]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = title.trim();
    if (!name) {
      setError("Give the note a title.");
      return;
    }
    const option = attachSelection(options, target, presetKey, attachTouched);
    const payload: Record<string, unknown> = {
      title: name,
      body,
      tags: tags
        .split(",")
        .map((tag) => tag.trim())
        .filter(Boolean),
    };
    if (option.endeavourId) {
      payload.endeavour_id = option.endeavourId;
      payload.item_id = option.itemId;
    }
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/notes", {
        method: "POST",
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
        body: JSON.stringify(payload),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        setError(
          errorMessage(
            result,
            "The note could not be created. Check the fields and try again.",
          ),
        );
        return;
      }
      const created = result as NoteDetail;
      if (typeof created.id !== "string") throw new Error();
      setTitle("");
      setBody("");
      setTarget(attachKey(options[0]));
      setAttachTouched(false);
      onCreated(created.id);
    } catch {
      setError(
        "The note could not be created. Check the local services and try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      className="note-compose"
      aria-label="New note"
      onClose={() => {
        if (open) onClose();
      }}
    >
      <div className="dialog-head">
        <b>New note</b>
        <button
          type="button"
          className="icon-btn"
          aria-label="Close"
          onClick={onClose}
        >
          <X aria-hidden="true" />
        </button>
      </div>
      <form className="capture-form" onSubmit={submit}>
        {vault ? <p className="note-compose-vault">Saves to {vault}</p> : null}
        <TitleField value={title} onChange={setTitle} />
        <label>
          Body <span className="note-optional">(optional)</span>
          <textarea
            value={body}
            onChange={(event) => setBody(event.target.value)}
            placeholder="Write in Markdown…"
          />
        </label>
        <AttachField
          options={options}
          value={target}
          onChange={(value) => {
            setAttachTouched(true);
            setTarget(value);
          }}
        />
        {error ? <p role="alert">{error}</p> : null}
        <div className="actions">
          <button className="primary" type="submit" disabled={busy}>
            {busy ? "Creating…" : "Create note"}
          </button>
          <button type="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </dialog>
  );
}

type NotesPageProps = {
  locale?: string;
  timezone?: string;
  data?: Notes | null;
  error?: string;
  loading?: boolean;
  reload?: Reload;
  containers?: Endeavour[];
  items?: Item[];
  initialId?: string | null;
  onOpenItem?: (id: string) => void;
  onOpenContainer?: (id: string) => void;
  onNewNote?: () => void;
  onSelectNote?: (id: string) => void;
};

type NotesPageViewProps = Omit<
  NotesPageProps,
  "data" | "error" | "loading" | "reload"
> & {
  data: Notes | null;
  error: string;
  loading: boolean;
  reload: Reload;
};

function NotesPageLive(props: NotesPageProps) {
  const { data, error, loading, reload } = useNotes();
  return (
    <NotesPageView
      {...props}
      data={data}
      error={error}
      loading={loading}
      reload={reload}
    />
  );
}

/** The Notes page: vault index, Markdown preview and edit actions. */
export function NotesPage(props: NotesPageProps) {
  if (props.data === undefined) return <NotesPageLive {...props} />;
  return (
    <NotesPageView
      {...props}
      data={props.data}
      error={props.error ?? ""}
      loading={props.loading ?? false}
      reload={props.reload ?? (async () => {})}
    />
  );
}

function NotesPageView({
  locale = "en-GB",
  timezone = "UTC",
  data,
  error,
  loading,
  reload,
  containers = [],
  items = [],
  initialId = null,
  onOpenItem = () => {},
  onOpenContainer = () => {},
  onNewNote,
  onSelectNote,
}: NotesPageViewProps) {
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<
    "all" | "learning" | "research" | "endeavour"
  >("all");
  const [endeavour, setEndeavour] = useState("");
  const [selected, setSelected] = useState<string | null>(initialId);
  const [detail, setDetail] = useState<NoteDetail | null>(null);
  const [detailError, setDetailError] = useState("");
  const [detailLoading, setDetailLoading] = useState(false);
  const [editing, setEditing] = useState(false);
  const [composerOpen, setComposerOpen] = useState(false);
  const detailRequest = useRef(0);
  const preview = useRef<HTMLElement>(null);
  const selectedRef = useRef<string | null>(selected);
  selectedRef.current = selected;

  const notes = data?.notes ?? [];
  const vault = data?.vault ?? "";
  const writable = data?.writable ?? false;

  useEffect(() => {
    if (!data) return;
    setSelected((current) =>
      data.notes.some((note) => note.id === current)
        ? current
        : data.notes.some((note) => note.id === initialId)
          ? initialId
          : (data.notes[0]?.id ?? null),
    );
  }, [data, initialId]);

  const loadDetail = useCallback(async () => {
    if (!selected) {
      setDetail(null);
      setDetailError("");
      setDetailLoading(false);
      return;
    }
    const id = ++detailRequest.current;
    setDetail(null);
    setDetailError("");
    setDetailLoading(true);
    try {
      const response = await fetch(
        `/api/notes/${encodeURIComponent(selected)}`,
        { cache: "no-store", signal: AbortSignal.timeout(15000) },
      );
      if (!response.ok) throw new Error();
      const result = (await response.json()) as NoteDetail;
      if (id !== detailRequest.current) return;
      if (typeof result.body !== "string" || typeof result.etag !== "string")
        throw new Error();
      setDetail(result);
    } catch {
      if (id !== detailRequest.current) return;
      setDetail(null);
      setDetailError(
        "This note could not be opened. It may have moved or been removed.",
      );
    } finally {
      if (id === detailRequest.current) setDetailLoading(false);
    }
  }, [selected]);

  useEffect(() => {
    setEditing(false);
    void loadDetail();
    return () => {
      detailRequest.current += 1;
    };
  }, [loadDetail]);

  const scoped = useMemo(
    () =>
      notes.filter((note) => {
        if (scope === "learning") return hasTag(note, "learning");
        if (scope === "research") return hasTag(note, "research");
        if (scope === "endeavour" && endeavour)
          return noteEndeavourId(note, items) === endeavour;
        return true;
      }),
    [notes, scope, endeavour, items],
  );
  const filtered = useMemo(
    () => scoped.filter((note) => matchesNote(note, query)),
    [scoped, query],
  );
  const learningCount = notes.filter((note) => hasTag(note, "learning")).length;
  const researchCount = notes.filter((note) => hasTag(note, "research")).length;
  useEffect(() => {
    if (!filtered.length) return;
    if (!filtered.some((note) => note.id === selected)) {
      setSelected(filtered[0].id);
    }
  }, [filtered, selected]);

  function choose(id: string) {
    setSelected(id);
    setEditing(false);
    onSelectNote?.(id);
    if (window.matchMedia("(max-width: 960px)").matches) {
      requestAnimationFrame(() =>
        preview.current?.scrollIntoView({ block: "start" }),
      );
    }
  }

  function newNote() {
    if (!writable) return;
    if (onNewNote) onNewNote();
    else setComposerOpen(true);
  }

  function moveFocus(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    const buttons = Array.from(
      event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>(
        ".note-row",
      ) ?? [],
    );
    const index = buttons.indexOf(event.currentTarget);
    if (index === -1) return;
    event.preventDefault();
    const offset = event.key === "ArrowDown" ? 1 : -1;
    buttons[(index + offset + buttons.length) % buttons.length]?.focus();
  }

  function parentChip(link: NoteLink, open: (id: string) => void) {
    if (link.missing || !link.name) {
      return (
        <span className="note-parent muted" key={`${link.kind}-${link.id}`}>
          {link.name || "Missing"} · missing
        </span>
      );
    }
    return (
      <button
        type="button"
        className="note-parent"
        key={`${link.kind}-${link.id}`}
        onClick={() => open(link.id)}
      >
        {link.name}
        <span>{link.kind === "item" ? "Item" : "Endeavour"}</span>
      </button>
    );
  }

  return (
    <section className="notes" aria-labelledby="notes-title">
      <header className="page-head notes-head">
        <div>
          <div className="eyebrow">
            <span className="live" aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
            Obsidian · Markdown vault
          </div>
          <h1 id="notes-title">Notes</h1>
          <p>
            Notes from your local vault. Search, preview, edit and open them in
            Obsidian.
          </p>
        </div>
        <div className="notes-actions">
          {vault ? (
            <span className="notes-vault">
              {vault} · {writable ? "Writable" : "Read-only"}
            </span>
          ) : null}
          <button
            type="button"
            className="primary"
            disabled={!writable}
            title={writable ? undefined : "The notes vault is read-only."}
            onClick={newNote}
          >
            <Plus aria-hidden="true" />
            New note
          </button>
        </div>
      </header>

      {data && !writable ? (
        <p className="notice">
          The notes vault is read-only. Notes can be opened but not created or
          edited here.
        </p>
      ) : null}

      {error && !data ? (
        <div className="notes-state" role="alert">
          <p>{error}</p>
          <button
            type="button"
            className="primary"
            onClick={() => void reload()}
          >
            <RefreshCw aria-hidden="true" />
            Try again
          </button>
        </div>
      ) : loading && !data ? (
        <p className="notes-state" role="status">
          Loading notes…
        </p>
      ) : notes.length === 0 ? (
        <div className="notes-empty">
          <p>
            No notes yet. Create a Markdown note in your Obsidian vault and it
            will appear here.
          </p>
          <div className="actions">
            <button
              type="button"
              className="primary"
              disabled={!writable}
              onClick={newNote}
            >
              <Plus aria-hidden="true" />
              New note
            </button>
            <button type="button" onClick={() => void reload()}>
              <RefreshCw aria-hidden="true" />
              Refresh
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="notes-toolbar">
            <label className="notes-search">
              <Search aria-hidden="true" />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Filter by title, tag or path…"
                aria-label="Filter notes"
              />
            </label>
            <span className="notes-count" role="status">
              {query.trim()
                ? `${filtered.length} of ${notes.length} notes`
                : `${notes.length} ${notes.length === 1 ? "note" : "notes"}`}
            </span>
          </div>

          <fieldset className="notes-filters" aria-label="Filter notes">
            {[
              ["all", "All", notes.length],
              ["learning", "Learning", learningCount],
              ["research", "Research", researchCount],
            ].map(([value, label, count]) => (
              <button
                key={String(value)}
                type="button"
                className="notes-filter-chip"
                aria-pressed={scope === value}
                onClick={() => {
                  setScope(value as "all" | "learning" | "research");
                  setEndeavour("");
                }}
              >
                {label} <span>{count}</span>
              </button>
            ))}
            <label className="notes-filter-select">
              <span>Endeavour</span>
              <select
                value={endeavour}
                onChange={(event) => {
                  const value = event.target.value;
                  setEndeavour(value);
                  setScope(value ? "endeavour" : "all");
                }}
              >
                <option value="">All endeavours</option>
                {containers.map((container) => (
                  <option key={container.id} value={container.id}>
                    {container.name}
                  </option>
                ))}
              </select>
            </label>
          </fieldset>

          <div className="notes-grid">
            <section className="notes-list" aria-label="Note list">
              {filtered.length ? (
                filtered.map((note) => (
                  <button
                    type="button"
                    key={note.id}
                    className="note-row"
                    aria-current={selected === note.id ? "true" : undefined}
                    onClick={() => choose(note.id)}
                    onKeyDown={moveFocus}
                  >
                    <span className="note-row-head">
                      <b>{note.title}</b>
                      <time dateTime={note.modified}>
                        {modifiedLabel(note.modified, locale, timezone)}
                      </time>
                    </span>
                    {note.excerpt ? (
                      <span className="note-excerpt">{note.excerpt}</span>
                    ) : null}
                    {note.tags.length ? (
                      <span className="note-tags">
                        {note.tags.map((tag) => (
                          <span key={tag}>{tag}</span>
                        ))}
                      </span>
                    ) : null}
                  </button>
                ))
              ) : (
                <p className="notes-list-empty">
                  {query.trim() || scope !== "all"
                    ? "No notes match the current filter."
                    : "No notes yet."}
                </p>
              )}
            </section>

            <section
              className="notes-preview"
              aria-label="Note preview"
              ref={preview}
            >
              {!selected ? (
                <div className="notes-state notes-state-empty">
                  <FolioArt />
                  <p>Select a note to preview it.</p>
                </div>
              ) : detailLoading ? (
                <p className="notes-state" role="status">
                  Loading note…
                </p>
              ) : detailError ? (
                <div className="notes-state" role="alert">
                  <p>{detailError}</p>
                  <button
                    type="button"
                    className="primary"
                    onClick={() => void loadDetail()}
                  >
                    <RefreshCw aria-hidden="true" />
                    Try again
                  </button>
                </div>
              ) : detail ? (
                <article className="note-preview" aria-labelledby="note-title">
                  <header className="note-head">
                    <div>
                      <h2 id="note-title">{detail.title}</h2>
                      <p className="note-path">{detail.path}</p>
                    </div>
                    <div className="note-head-actions">
                      <button
                        type="button"
                        className="note-open"
                        disabled={!writable}
                        aria-expanded={editing}
                        title={
                          writable ? undefined : "The notes vault is read-only."
                        }
                        onClick={() => setEditing(!editing)}
                      >
                        <Pencil aria-hidden="true" />
                        Edit
                      </button>
                      <a
                        className="note-open"
                        href={obsidianLink(vault, detail.path)}
                      >
                        <ExternalLink aria-hidden="true" />
                        Open in Obsidian
                      </a>
                    </div>
                  </header>

                  {editing ? (
                    <NoteEditor
                      detail={detail}
                      containers={containers}
                      items={items}
                      onSaved={(saved) => {
                        if (saved.id !== selectedRef.current) {
                          void reload();
                          return;
                        }
                        setDetail(saved);
                        setEditing(false);
                        void reload();
                      }}
                      onReload={() => {
                        setEditing(false);
                        void loadDetail();
                      }}
                      onCancel={() => setEditing(false)}
                    />
                  ) : (
                    <>
                      <div className="note-meta">
                        <span>
                          Modified{" "}
                          {modifiedLabel(detail.modified, locale, timezone)}
                        </span>
                        {detail.tags.map((tag) => (
                          <span className="note-tag" key={tag}>
                            {tag}
                          </span>
                        ))}
                      </div>
                      {detail.endeavour || detail.item ? (
                        <div className="note-parents">
                          {detail.endeavour
                            ? parentChip(detail.endeavour, onOpenContainer)
                            : null}
                          {detail.item
                            ? parentChip(detail.item, onOpenItem)
                            : null}
                        </div>
                      ) : null}
                      <div className="note-markdown">
                        <Markdown remarkPlugins={[remarkGfm]}>
                          {detail.body}
                        </Markdown>
                      </div>
                    </>
                  )}
                </article>
              ) : (
                <p className="notes-state">Select a note to preview it.</p>
              )}
            </section>
          </div>
        </>
      )}

      {!onNewNote ? (
        <NoteComposer
          open={composerOpen}
          preset={null}
          containers={containers}
          items={items}
          vault={vault}
          onClose={() => setComposerOpen(false)}
          onCreated={(id) => {
            setComposerOpen(false);
            setSelected(id);
            onSelectNote?.(id);
            void reload();
          }}
        />
      ) : null}
    </section>
  );
}
