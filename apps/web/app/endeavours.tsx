"use client";
import { Archive, ArchiveRestore, FolderTree, Pencil } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import {
  containerRows,
  endeavourPayload,
  isHexColour,
} from "./endeavour-helpers.mjs";

export type Kind = "goal" | "project" | "milestone" | "task" | "commitment";

export type Status = "active" | "paused" | "done";

export type ContainerStatus = "active" | "paused";

export type ReviewCadence = "none" | "weekly" | "monthly" | "quarterly";

export type Week = { week_start: string; count: number; met: boolean };

export type Endeavour = {
  id: string;
  name: string;
  why: string;
  description: string;
  colour: string;
  icon: string;
  review_cadence: ReviewCadence;
  next_review_on: string | null;
  status: ContainerStatus;
  sort_order: number;
  archived: boolean;
  is_general: boolean;
  item_count: number;
  open_item_count: number;
  review_due: boolean;
  created_at: string;
  updated_at: string;
};

export type Item = {
  id: string;
  endeavour_id: string;
  parent_item_id: string | null;
  kind: Kind;
  name: string;
  description: string;
  status: Status;
  priority: number;
  due_at: string | null;
  target_at: string | null;
  times_per_week: number | null;
  completed_at: string | null;
  sort_order: number;
  created_at: string;
  updated_at: string;
  archived: boolean;
  linked_ids: string[];
  checkin_dates: string[];
  streak_weeks: number;
  recent_weeks: Week[];
};

type Draft = { name: string; description: string; colour: string };
const blank: Draft = { name: "", description: "", colour: "#5ab9fc" };

export function useEndeavours(enabled: boolean) {
  const [endeavours, setEndeavours] = useState<Endeavour[] | null>(null);
  const [items, setItems] = useState<Item[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try {
      const [containerResponse, itemResponse] = await Promise.all([
        fetch("/api/endeavours", {
          cache: "no-store",
          signal: AbortSignal.timeout(15000),
        }),
        fetch("/api/items", {
          cache: "no-store",
          signal: AbortSignal.timeout(15000),
        }),
      ]);
      if (!containerResponse.ok || !itemResponse.ok) throw new Error();
      const [containerList, itemList] = await Promise.all([
        containerResponse.json() as Promise<Endeavour[]>,
        itemResponse.json() as Promise<Item[]>,
      ]);
      setEndeavours(containerRows(containerList, true));
      setItems(itemList);
      setError("");
    } catch {
      setEndeavours(null);
      setItems(null);
      setError(
        "Endeavours are unavailable. Check the local services and try again.",
      );
    }
  }, []);
  const mutate = useCallback(
    async (
      method: "POST" | "PATCH" | "DELETE",
      url: string,
      data: object = {},
    ) => {
      setBusy(true);
      setError("");
      try {
        const response = await fetch(url, {
          method,
          cache: "no-store",
          signal: AbortSignal.timeout(15000),
          headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
          body: JSON.stringify(data),
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
          setError(
            typeof result.detail === "string"
              ? result.detail
              : "Check the fields and try again.",
          );
          return false;
        }
        await load();
        return true;
      } catch {
        setError(
          "Endeavours are unavailable. Check the local services and try again.",
        );
        return false;
      } finally {
        setBusy(false);
      }
    },
    [load],
  );
  useEffect(() => {
    if (enabled) void load();
  }, [enabled, load]);
  return { endeavours, items, busy, error, load, mutate };
}

export type EndeavoursState = ReturnType<typeof useEndeavours>;

export function EndeavoursPage({
  endeavours,
}: {
  endeavours: EndeavoursState;
}) {
  const { endeavours: list, busy, error, mutate } = endeavours;
  const [draft, setDraft] = useState<Draft>(blank);
  const [editing, setEditing] = useState<string | null>(null);
  const [showArchived, setShowArchived] = useState(false);
  const ordered = containerRows(list ?? [], true);
  const active = ordered.filter((endeavour) => !endeavour.archived);
  const archived = ordered.filter((endeavour) => endeavour.archived);
  function reset() {
    setEditing(null);
    setDraft(blank);
  }
  function edit(endeavour: Endeavour) {
    setEditing(endeavour.id);
    setDraft({
      name: endeavour.name,
      description: endeavour.description,
      colour: endeavour.colour,
    });
  }
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const payload = endeavourPayload(draft);
    if (!payload.name || !isHexColour(payload.colour)) return;
    const saved = editing
      ? await mutate("PATCH", `/api/endeavours/${editing}`, payload)
      : await mutate("POST", "/api/endeavours", payload);
    if (saved) reset();
  }
  function row(endeavour: Endeavour) {
    return (
      <div className="endeavour" key={endeavour.id}>
        <i style={{ background: endeavour.colour }} />
        <span>
          <b>{endeavour.name}</b>
          {endeavour.description && <em>{endeavour.description}</em>}
        </span>
        <button
          type="button"
          disabled={busy || endeavour.is_general}
          onClick={() => edit(endeavour)}
          aria-label={`Edit ${endeavour.name}`}
        >
          <Pencil />
        </button>
        <button
          type="button"
          disabled={busy || endeavour.is_general}
          onClick={() =>
            mutate(
              "POST",
              `/api/endeavours/${endeavour.id}/${
                endeavour.archived ? "restore" : "archive"
              }`,
              {},
            )
          }
          aria-label={
            endeavour.archived
              ? `Restore ${endeavour.name}`
              : `Archive ${endeavour.name}`
          }
        >
          {endeavour.archived ? <ArchiveRestore /> : <Archive />}
        </button>
      </div>
    );
  }
  return (
    <section className="detail endeavours">
      <FolderTree />
      <h1>Endeavours</h1>
      <p>
        Group your projects, goals and notes into the parts of life you care
        about.
      </p>
      <form className="preferences" onSubmit={submit}>
        <label>
          Name
          <input
            value={draft.name}
            maxLength={80}
            required
            onChange={(event) =>
              setDraft({ ...draft, name: event.target.value })
            }
          />
        </label>
        <label>
          Description
          <input
            value={draft.description}
            maxLength={2000}
            onChange={(event) =>
              setDraft({ ...draft, description: event.target.value })
            }
          />
        </label>
        <label>
          Colour
          <input
            type="color"
            value={draft.colour}
            onChange={(event) =>
              setDraft({ ...draft, colour: event.target.value })
            }
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button className="primary" type="submit" disabled={busy}>
            {editing ? "Save endeavour" : "Add endeavour"}
          </button>
          {editing && (
            <button type="button" disabled={busy} onClick={reset}>
              Cancel
            </button>
          )}
        </div>
      </form>
      <h2>Your endeavours</h2>
      {list === null ? (
        <p role="status">Loading endeavours…</p>
      ) : active.length ? (
        <div className="panel">{active.map(row)}</div>
      ) : (
        <p>No endeavours yet. Add one above to get started.</p>
      )}
      {archived.length > 0 && (
        <>
          <button
            type="button"
            aria-expanded={showArchived}
            onClick={() => setShowArchived(!showArchived)}
          >
            {showArchived ? "Hide" : "Show"} archived ({archived.length})
          </button>
          {showArchived && <div className="panel">{archived.map(row)}</div>}
        </>
      )}
    </section>
  );
}
