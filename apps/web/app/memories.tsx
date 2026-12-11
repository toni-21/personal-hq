"use client";
import { Pencil, Plus, Search, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  filterMemories,
  memoryPath,
  memoryTypeLabel,
} from "./memory-helpers.mjs";
import type { Memory, MemoryKind } from "./memory-types";

type Reload = () => Promise<void>;

export function useMemories() {
  const [data, setData] = useState<Memory[] | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/memories", { cache: "no-store" });
      if (!response.ok) throw new Error();
      const rows = (await response.json()) as Memory[];
      if (!Array.isArray(rows)) throw new Error();
      setData(rows);
    } catch {
      setData(null);
      setError(
        "Open WebUI memory is unavailable. Start Open WebUI and try again.",
      );
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  return { data, error, loading, reload: load };
}

function errorMessage(result: unknown, fallback: string) {
  const detail =
    result && typeof result === "object" && "detail" in result
      ? (result as { detail?: unknown }).detail
      : undefined;
  return typeof detail === "string" ? detail : fallback;
}

function MemoryDialog({
  memory,
  onClose,
  onSaved,
}: {
  memory: Memory | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [content, setContent] = useState(memory?.content ?? "");
  const [type, setType] = useState<MemoryKind>(memory?.type ?? "context");
  const [path, setPath] = useState(memory?.path ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    ref.current?.showModal();
  }, []);

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(
        memory ? `/api/memories/${memory.id}` : "/api/memories",
        {
          method: memory ? "PATCH" : "POST",
          headers: {
            "Content-Type": "application/json",
            "X-HQ-Request": "1",
          },
          body: JSON.stringify({
            content,
            type,
            path: path.trim() || null,
          }),
        },
      );
      if (!response.ok) {
        setError(
          errorMessage(
            await response.json().catch(() => null),
            "Memory was not saved.",
          ),
        );
        return;
      }
      await onSaved();
      onClose();
    } catch {
      setError("Memory was not saved. Check the local services.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={ref}
      className="memory-dialog"
      aria-label={memory ? "Edit memory" : "Add memory"}
      onClose={onClose}
    >
      <form onSubmit={save}>
        <div className="dialog-head">
          <b>{memory ? "Edit memory" : "Add memory"}</b>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close"
            onClick={onClose}
          >
            ×
          </button>
        </div>
        <label>
          Memory
          <textarea
            value={content}
            maxLength={2000}
            required
            rows={5}
            onChange={(event) => setContent(event.target.value)}
          />
        </label>
        <div className="memory-form-row">
          <label>
            Type
            <select
              value={type}
              onChange={(event) => setType(event.target.value as MemoryKind)}
            >
              <option value="context">Context</option>
              <option value="user">Profile</option>
            </select>
          </label>
          <label>
            Path
            <input
              value={path}
              maxLength={200}
              placeholder="Optional"
              onChange={(event) => setPath(event.target.value)}
            />
          </label>
        </div>
        {error ? <p role="alert">{error}</p> : null}
        <div className="memory-form-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : memory ? "Save" : "Add"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

export function MemoryPage({
  data,
  error,
  loading,
  reload,
  focusId,
}: {
  data: Memory[] | null;
  error: string;
  loading: boolean;
  reload: Reload;
  focusId?: string | null;
}) {
  const [query, setQuery] = useState("");
  const [dialog, setDialog] = useState<{ memory: Memory | null } | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState("");
  const memories = data ?? [];
  const matches = filterMemories(memories, query);

  useEffect(() => {
    if (focusId) {
      document
        .getElementById(`memory-${focusId}`)
        ?.scrollIntoView({ block: "center" });
    }
  }, [focusId]);

  async function remove(id: string) {
    setDeleting(true);
    setActionError("");
    try {
      const response = await fetch(`/api/memories/${id}`, {
        method: "DELETE",
        headers: {
          "Content-Type": "application/json",
          "X-HQ-Request": "1",
        },
      });
      if (!response.ok) throw new Error();
      await reload();
      setConfirming(null);
    } catch {
      setActionError("Memory was not deleted. Check the local services.");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <section className="memory-page">
      <div className="page-head memory-head">
        <div>
          <p className="eyebrow">Open WebUI · Review</p>
          <h1>Memory</h1>
          <p>What the assistant remembers between conversations.</p>
        </div>
        <button
          type="button"
          className="primary"
          onClick={() => setDialog({ memory: null })}
        >
          <Plus aria-hidden="true" />
          Add memory
        </button>
      </div>

      <div className="memory-toolbar">
        <div className="notes-search">
          <Search aria-hidden="true" />
          <input
            aria-label="Search memory"
            placeholder="Search memory…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
        <span className="notes-count">
          {matches.length} of {memories.length}
        </span>
      </div>

      {loading ? (
        <p role="status" className="memory-state">
          Loading memory…
        </p>
      ) : error ? (
        <section className="empty memory-state">
          <h2>Memory is unavailable</h2>
          <p>{error}</p>
          <button type="button" className="primary" onClick={reload}>
            Try again
          </button>
        </section>
      ) : matches.length ? (
        <ul className="memory-list">
          {matches.map((memory) => (
            <li
              id={`memory-${memory.id}`}
              key={memory.id}
              className={
                focusId === memory.id ? "memory-row focus" : "memory-row"
              }
            >
              <div className="memory-body">
                <p>{memory.content}</p>
                <small>
                  {memoryTypeLabel(memory.type)} · {memoryPath(memory)}
                </small>
              </div>
              <div className="memory-actions">
                <button
                  type="button"
                  className="icon-btn"
                  aria-label="Edit memory"
                  onClick={() => setDialog({ memory })}
                >
                  <Pencil aria-hidden="true" />
                </button>
                {confirming === memory.id ? (
                  <>
                    <button
                      type="button"
                      className="danger"
                      disabled={deleting}
                      onClick={() => void remove(memory.id)}
                    >
                      {deleting ? "Deleting…" : "Confirm"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirming(null)}
                      disabled={deleting}
                    >
                      Cancel
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    className="icon-btn"
                    aria-label="Delete memory"
                    onClick={() => setConfirming(memory.id)}
                  >
                    <Trash2 aria-hidden="true" />
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <section className="empty memory-state">
          <h2>{query ? "No matching memories" : "No memories yet"}</h2>
          <p>
            {query
              ? "Try a different word."
              : "Open WebUI adds memories as you chat. You can add one here too."}
          </p>
        </section>
      )}

      {actionError ? <p role="alert">{actionError}</p> : null}

      {dialog ? (
        <MemoryDialog
          key={dialog.memory?.id ?? "new"}
          memory={dialog.memory}
          onClose={() => setDialog(null)}
          onSaved={reload}
        />
      ) : null}
    </section>
  );
}
