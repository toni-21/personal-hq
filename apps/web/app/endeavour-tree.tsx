"use client";
import type { LucideIcon } from "lucide-react";
import {
  Activity,
  Archive,
  ArchiveRestore,
  BookOpen,
  Briefcase,
  Check,
  ChevronRight,
  Compass,
  Dumbbell,
  Flag,
  Flame,
  Folder,
  Heart,
  House,
  Layers,
  Link,
  Move,
  Pencil,
  Plus,
  Repeat,
  Sparkles,
  Sprout,
  SquareCheck,
  Star,
  Target,
  Trash2,
  Wallet,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import {
  allowedChildKinds,
  canMoveItem,
  containerRows,
  endeavourPayload,
  isHexColour,
  itemBreadcrumbs,
  itemDescendants,
  itemRows,
  itemTaskCounts,
  kindLabel,
  statusLabel,
} from "./endeavour-helpers.mjs";
import type {
  Endeavour,
  Item,
  Kind,
  ReviewCadence,
  Status,
} from "./endeavours";
import { itemPath, notesForEndeavour, notesForItem } from "./note-helpers.mjs";
import { NoteList } from "./note-list";
import type { NoteSummary } from "./note-types";
import type { NotePreset } from "./notes";

type Mutate = (
  method: "POST" | "PATCH" | "DELETE",
  path: string,
  data?: object,
) => Promise<boolean>;

type TreeItem = Item & { sort_order: number };

function treeOf(items: Item[]) {
  return items as TreeItem[];
}

const kindIcons: Record<Kind, LucideIcon> = {
  goal: Target,
  project: Folder,
  milestone: Flag,
  task: SquareCheck,
  commitment: Repeat,
};

export function KindIcon({ kind }: { kind: Kind }) {
  const Icon = kindIcons[kind] ?? Layers;
  return <Icon className="kind-icon" aria-hidden="true" />;
}

const containerIcons: Record<string, LucideIcon> = {
  Layers,
  Target,
  Folder,
  Flag,
  SquareCheck,
  Repeat,
  Heart,
  Briefcase,
  BookOpen,
  House,
  Activity,
  Sprout,
  Compass,
  Star,
  Wallet,
  Dumbbell,
};

const iconNames = Object.keys(containerIcons);

export function ContainerIcon({
  name,
  className,
}: {
  name: string;
  className?: string;
}) {
  const Icon = containerIcons[name] ?? Layers;
  return <Icon className={className} aria-hidden="true" />;
}

function iconLabel(name: string) {
  return name.replace(/([a-z])([A-Z])/g, "$1 $2");
}

function localDate(timezone: string) {
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: timezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(new Date());
    const value = (type: string) =>
      parts.find((part) => part.type === type)?.value ?? "";
    return `${value("year")}-${value("month")}-${value("day")}`;
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function dayLabel(value: string | null) {
  if (!value) return null;
  return new Date(value).toLocaleDateString("en-GB", {
    timeZone: "UTC",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function shortDay(value: string) {
  return new Date(`${value}T00:00:00Z`).toLocaleDateString("en-GB", {
    timeZone: "UTC",
    day: "numeric",
    month: "short",
  });
}

function dateValue(value: string | null) {
  return value ? value.slice(0, 10) : "";
}

const priorities = ["None", "Low", "Medium", "High"];

/**
 * The sidebar: flat Endeavours, General first, each opening its item tree.
 */
export function EndeavourTree({
  containers,
  items,
  selectedId,
  showArchived,
  onSelectContainer,
  onSelectItem,
  onToggleArchived,
  onNew,
}: {
  containers: Endeavour[];
  items: Item[];
  selectedId?: string | null;
  showArchived: boolean;
  onSelectContainer: (id: string) => void;
  onSelectItem: (id: string) => void;
  onToggleArchived: () => void;
  onNew: () => void;
}) {
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const tree = useMemo(() => treeOf(items), [items]);
  const visible = useMemo(
    () => containerRows(containers, showArchived),
    [containers, showArchived],
  );
  const rows = useMemo(
    () =>
      new Map(
        visible.map((container) => [
          container.id,
          itemRows(tree, container.id, showArchived),
        ]),
      ),
    [visible, tree, showArchived],
  );

  useEffect(() => {
    if (!visible.length) return;
    setExpanded((current) => {
      if (current.size) return current;
      const first =
        visible.find((container) => container.is_general) ?? visible[0];
      return new Set([first.id]);
    });
  }, [visible]);

  useEffect(() => {
    if (!selectedId) return;
    const container =
      visible.find((entry) => entry.id === selectedId) ??
      items.find((entry) => entry.id === selectedId);
    if (!container) return;
    const id =
      "endeavour_id" in container ? container.endeavour_id : container.id;
    setExpanded((current) =>
      current.has(id) ? current : new Set(current).add(id),
    );
  }, [selectedId, visible, items]);

  function toggle(id: string) {
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const archived =
    containers.filter((container) => container.archived).length +
    items.filter((item) => item.archived).length;

  return (
    <div className="endeavour-tree">
      <div className="side-label">
        <span>Endeavours</span>
        <button type="button" aria-label="New endeavour" onClick={onNew}>
          <Plus aria-hidden="true" />
        </button>
      </div>
      {visible.length ? (
        <nav className="tree" aria-label="Endeavours">
          <ul className="tree-list">
            {visible.map((container) => {
              const children = rows.get(container.id) ?? [];
              const isOpen = expanded.has(container.id);
              return (
                <li key={container.id}>
                  <div
                    className="tree-row kind-container"
                    data-archived={container.archived || undefined}
                  >
                    {children.length ? (
                      <button
                        type="button"
                        className="tree-toggle"
                        aria-label={`${isOpen ? "Collapse" : "Expand"} ${container.name}`}
                        aria-expanded={isOpen}
                        onClick={() => toggle(container.id)}
                      >
                        <ChevronRight className="chev" aria-hidden="true" />
                      </button>
                    ) : (
                      <span className="tree-toggle" aria-hidden="true" />
                    )}
                    <button
                      type="button"
                      className="tree-link"
                      aria-current={
                        selectedId === container.id ? "page" : undefined
                      }
                      onClick={() => onSelectContainer(container.id)}
                    >
                      <i
                        className="dot"
                        style={{ background: container.colour }}
                        aria-hidden="true"
                      />
                      <ContainerIcon
                        name={container.icon}
                        className="kind-icon"
                      />
                      <span className="name">{container.name}</span>
                      {container.is_general ? (
                        <span className="state">Home</span>
                      ) : null}
                      {container.archived ? (
                        <span className="state">Archived</span>
                      ) : null}
                    </button>
                  </div>
                  {isOpen && children.length ? (
                    <div className="tree-children">
                      <ul className="tree-list">
                        {children.map(({ item, depth }) => (
                          <li key={item.id}>
                            <div
                              className={`tree-row kind-${item.kind}`}
                              data-archived={item.archived || undefined}
                            >
                              <span
                                className="tree-toggle"
                                aria-hidden="true"
                              />
                              <button
                                type="button"
                                className="tree-link"
                                style={{ paddingLeft: depth * 14 }}
                                aria-current={
                                  selectedId === item.id ? "page" : undefined
                                }
                                onClick={() => onSelectItem(item.id)}
                              >
                                <KindIcon kind={item.kind} />
                                <span className="name">{item.name}</span>
                                {item.kind === "commitment" &&
                                item.times_per_week ? (
                                  <span className="count">
                                    {item.checkin_dates.length}/
                                    {item.times_per_week}
                                  </span>
                                ) : null}
                                {item.status !== "active" ? (
                                  <span className="state">
                                    {statusLabel(item.status)}
                                  </span>
                                ) : null}
                              </button>
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        </nav>
      ) : (
        <p className="tree-empty">No endeavours yet.</p>
      )}
      {archived > 0 ? (
        <button
          type="button"
          className="archived-toggle"
          aria-pressed={showArchived}
          onClick={onToggleArchived}
        >
          <Archive aria-hidden="true" />
          {showArchived ? "Hide archived" : `Show archived (${archived})`}
        </button>
      ) : null}
    </div>
  );
}

type ContainerDraft = {
  name: string;
  why: string;
  description: string;
  colour: string;
  icon: string;
  review_cadence: ReviewCadence;
  next_review_on: string;
  status: "active" | "paused";
};

function containerDraft(container?: Endeavour): ContainerDraft {
  return {
    name: container?.name ?? "",
    why: container?.why ?? "",
    description: container?.description ?? "",
    colour: container?.colour ?? "#5ab9fc",
    icon: container?.icon ?? "Layers",
    review_cadence: container?.review_cadence ?? "none",
    next_review_on: dateValue(container?.next_review_on ?? null),
    status: container?.status ?? "active",
  };
}

/** Container create/edit form. General's name stays fixed. */
export function ContainerForm({
  container,
  busy,
  error,
  mutate,
  onDone,
  onCancel,
}: {
  container?: Endeavour;
  busy: boolean;
  error: string;
  mutate: Mutate;
  onDone: () => void;
  onCancel?: () => void;
}) {
  const [draft, setDraft] = useState<ContainerDraft>(() =>
    containerDraft(container),
  );
  const [localError, setLocalError] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = draft.name.trim();
    if (!name) {
      setLocalError("Give the Endeavour a name.");
      return;
    }
    if (!isHexColour(draft.colour)) {
      setLocalError("Choose a six-digit hex colour.");
      return;
    }
    const payload: Record<string, unknown> = endeavourPayload({
      ...draft,
      next_review_on: draft.next_review_on || null,
    });
    if (container) payload.status = draft.status;
    setLocalError("");
    const saved = container
      ? await mutate("PATCH", `/api/endeavours/${container.id}`, payload)
      : await mutate("POST", "/api/endeavours", payload);
    if (saved) onDone();
  }

  return (
    <form className="capture-form" onSubmit={submit}>
      <label>
        Name
        <input
          value={draft.name}
          maxLength={80}
          required
          disabled={Boolean(container?.is_general)}
          onChange={(event) => setDraft({ ...draft, name: event.target.value })}
        />
      </label>
      <label>
        Why / intention
        <textarea
          value={draft.why}
          maxLength={2000}
          placeholder="What is this part of life for?"
          onChange={(event) => setDraft({ ...draft, why: event.target.value })}
        />
      </label>
      <label>
        Description
        <textarea
          value={draft.description}
          maxLength={2000}
          onChange={(event) =>
            setDraft({ ...draft, description: event.target.value })
          }
        />
      </label>
      <div className="field-row">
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
        <label>
          Icon
          <select
            value={draft.icon}
            onChange={(event) =>
              setDraft({ ...draft, icon: event.target.value })
            }
          >
            {iconNames.map((name) => (
              <option key={name} value={name}>
                {iconLabel(name)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="field-row">
        <label>
          Review cadence
          <select
            value={draft.review_cadence}
            onChange={(event) =>
              setDraft({
                ...draft,
                review_cadence: event.target.value as ReviewCadence,
              })
            }
          >
            <option value="none">No review</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
            <option value="quarterly">Quarterly</option>
          </select>
        </label>
        <label>
          Next review
          <input
            type="date"
            value={draft.next_review_on}
            onChange={(event) =>
              setDraft({ ...draft, next_review_on: event.target.value })
            }
          />
        </label>
      </div>
      {container ? (
        <label>
          Status
          <select
            value={draft.status}
            onChange={(event) =>
              setDraft({
                ...draft,
                status: event.target.value as "active" | "paused",
              })
            }
          >
            <option value="active">Active</option>
            <option value="paused">Paused</option>
          </select>
        </label>
      ) : null}
      {localError ? <p role="alert">{localError}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <div className="actions">
        <button className="primary" type="submit" disabled={busy}>
          {busy ? "Saving…" : container ? "Save Endeavour" : "Create Endeavour"}
        </button>
        {onCancel ? (
          <button type="button" disabled={busy} onClick={onCancel}>
            Cancel
          </button>
        ) : null}
      </div>
    </form>
  );
}

type ItemDraft = {
  name: string;
  description: string;
  status: Status;
  priority: string;
  due: string;
  target: string;
  times: string;
};

function itemDraft(item?: Item): ItemDraft {
  return {
    name: item?.name ?? "",
    description: item?.description ?? "",
    status: item?.status ?? "active",
    priority: String(item?.priority ?? 0),
    due: dateValue(item?.due_at ?? null),
    target: dateValue(item?.target_at ?? null),
    times: item?.times_per_week ? String(item.times_per_week) : "3",
  };
}

export type ItemTarget = {
  endeavourId: string;
  parentId: string | null;
  parentKind: Kind | null;
  parentName: string;
  containerName: string;
};

/** New item form; the parent is fixed and only allowed kinds are offered. */
export function ItemForm({
  target,
  busy,
  error,
  mutate,
  onDone,
  onCancel,
}: {
  target: ItemTarget;
  busy: boolean;
  error: string;
  mutate: Mutate;
  onDone: () => void;
  onCancel: () => void;
}) {
  const options = allowedChildKinds(target.parentKind) as Kind[];
  const [draft, setDraft] = useState<ItemDraft>(() => itemDraft());
  const [kind, setKind] = useState<Kind>(() =>
    options.includes("task") ? "task" : (options[0] ?? "task"),
  );
  const [localError, setLocalError] = useState("");

  useEffect(() => {
    if (!options.includes(kind) && options.length) {
      setKind(options.includes("task") ? "task" : options[0]);
    }
  }, [options, kind]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = draft.name.trim();
    if (!name) {
      setLocalError("Give the item a name.");
      return;
    }
    if (!options.includes(kind)) {
      setLocalError("That kind cannot sit under this parent.");
      return;
    }
    const weekly = Number(draft.times);
    if (
      kind === "commitment" &&
      (!Number.isInteger(weekly) || weekly < 1 || weekly > 7)
    ) {
      setLocalError("Commitments need a weekly target between 1 and 7.");
      return;
    }
    const payload: Record<string, unknown> = {
      endeavour_id: target.endeavourId,
      parent_item_id: target.parentId,
      kind,
      name,
      description: draft.description.trim(),
      status: draft.status,
      priority: Number(draft.priority),
    };
    if (kind === "task" || kind === "milestone") {
      payload.due_at = draft.due ? `${draft.due}T00:00:00Z` : null;
    }
    if (kind === "goal" || kind === "project") {
      payload.target_at = draft.target ? `${draft.target}T00:00:00Z` : null;
    }
    if (kind === "commitment") payload.times_per_week = weekly;
    setLocalError("");
    const saved = await mutate("POST", "/api/items", payload);
    if (saved) onDone();
  }

  return (
    <form className="capture-form" onSubmit={submit}>
      <p className="parent-note">
        In <b>{target.containerName}</b>
        {target.parentId ? (
          <>
            {" "}
            under <b>{target.parentName}</b>
          </>
        ) : null}
      </p>
      <label>
        Name
        <input
          value={draft.name}
          maxLength={80}
          required
          onChange={(event) => setDraft({ ...draft, name: event.target.value })}
        />
      </label>
      <div className="field-row">
        <label>
          Kind
          <select
            value={kind}
            onChange={(event) => {
              const next = event.target.value as Kind;
              setKind(next);
              if (next === "commitment" && draft.status === "done") {
                setDraft({ ...draft, status: "active" });
              }
            }}
          >
            {options.map((value) => (
              <option key={value} value={value}>
                {kindLabel(value)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Status
          <select
            value={draft.status}
            onChange={(event) =>
              setDraft({ ...draft, status: event.target.value as Status })
            }
          >
            <option value="active">Active</option>
            <option value="paused">Paused</option>
            {kind !== "commitment" ? <option value="done">Done</option> : null}
          </select>
        </label>
      </div>
      <label>
        Description
        <textarea
          value={draft.description}
          maxLength={2000}
          onChange={(event) =>
            setDraft({ ...draft, description: event.target.value })
          }
        />
      </label>
      <div className="field-row">
        <label>
          Priority
          <select
            value={draft.priority}
            onChange={(event) =>
              setDraft({ ...draft, priority: event.target.value })
            }
          >
            {priorities.map((label, value) => (
              <option key={label} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {kind === "task" || kind === "milestone" ? (
          <label>
            Due date
            <input
              type="date"
              value={draft.due}
              onChange={(event) =>
                setDraft({ ...draft, due: event.target.value })
              }
            />
          </label>
        ) : kind === "goal" || kind === "project" ? (
          <label>
            Target date
            <input
              type="date"
              value={draft.target}
              onChange={(event) =>
                setDraft({ ...draft, target: event.target.value })
              }
            />
          </label>
        ) : (
          <label>
            Weekly target
            <select
              value={draft.times}
              onChange={(event) =>
                setDraft({ ...draft, times: event.target.value })
              }
            >
              {[1, 2, 3, 4, 5, 6, 7].map((value) => (
                <option key={value} value={value}>
                  {value} {value === 1 ? "day" : "days"} a week
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {localError ? <p role="alert">{localError}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <div className="actions">
        <button className="primary" type="submit" disabled={busy}>
          {busy ? "Creating…" : "Add item"}
        </button>
        <button type="button" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function ReviewState({
  container,
  timezone,
}: {
  container: Endeavour;
  timezone: string;
}) {
  if (container.review_cadence === "none" && !container.next_review_on) {
    return <span className="muted">No review scheduled</span>;
  }
  const due =
    container.next_review_on !== null &&
    container.next_review_on <= localDate(timezone);
  return (
    <>
      {container.review_cadence !== "none" ? (
        <span>
          {container.review_cadence[0].toUpperCase() +
            container.review_cadence.slice(1)}{" "}
          review
        </span>
      ) : null}
      {container.next_review_on ? (
        <span className={due ? "review-due" : undefined}>
          {due ? "Review due · " : "Next review · "}
          {shortDay(container.next_review_on)}
        </span>
      ) : null}
    </>
  );
}

/** The selected Endeavour container and its item tree. */
export function ContainerDetail({
  container,
  items,
  busy,
  error,
  timezone,
  showArchived,
  mutate,
  notes,
  notesError,
  notesLoading,
  notesWritable,
  onOpenNote,
  onAddNote,
  onSelectItem,
  onAddItem,
  onAskAi,
  onDelete,
  onArchived,
}: {
  container: Endeavour;
  items: Item[];
  busy: boolean;
  error: string;
  timezone: string;
  showArchived: boolean;
  mutate: Mutate;
  notes: NoteSummary[];
  notesError: string;
  notesLoading: boolean;
  notesWritable: boolean;
  onOpenNote: (id: string) => void;
  onAddNote: (preset: NotePreset) => void;
  onSelectItem: (id: string) => void;
  onAddItem: (target: ItemTarget) => void;
  onAskAi: (target: {
    id: string;
    name: string;
    type: "container" | "item";
  }) => void;
  onDelete: () => void;
  onArchived: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const tree = useMemo(() => treeOf(items), [items]);
  const rows = useMemo(
    () => itemRows(tree, container.id, showArchived),
    [tree, container.id, showArchived],
  );
  const scoped = useMemo(
    () =>
      items.filter(
        (item) =>
          item.endeavour_id === container.id &&
          (showArchived || !item.archived),
      ),
    [items, container.id, showArchived],
  );
  const tasks = useMemo(() => {
    let done = 0;
    let total = 0;
    for (const item of scoped) {
      if (item.kind !== "task") continue;
      total += 1;
      if (item.status === "done") done += 1;
    }
    return { done, total };
  }, [scoped]);
  const open = scoped.filter((item) => item.status === "active").length;
  const noteGroups = useMemo(
    () =>
      notesForEndeavour(notes, container.id, items, showArchived) as {
        direct: NoteSummary[];
        groups: Array<{ item: Item; notes: NoteSummary[] }>;
      },
    [notes, container.id, items, showArchived],
  );
  const noteCount =
    noteGroups.direct.length +
    noteGroups.groups.reduce((total, group) => total + group.notes.length, 0);

  async function toggleArchive() {
    const archiving = !container.archived;
    const saved = await mutate(
      "POST",
      `/api/endeavours/${container.id}/${archiving ? "archive" : "restore"}`,
      {},
    );
    if (saved && archiving) onArchived();
  }

  return (
    <article className="detail" aria-labelledby="detail-title">
      <nav className="breadcrumbs" aria-label="Breadcrumb">
        <span className="top-level">Endeavours</span>
      </nav>

      <header className="detail-head">
        <div className="detail-title">
          <span
            className="kind-badge container-badge"
            style={{ color: container.colour }}
          >
            <ContainerIcon name={container.icon} className="kind-icon" />
          </span>
          <div>
            <h1 id="detail-title">{container.name}</h1>
            <div className="chips">
              <span className="chip">Endeavour</span>
              <span
                className={`chip ${container.status === "paused" ? "amber" : ""}`}
              >
                {container.status === "paused" ? "Paused" : "Active"}
              </span>
              {container.archived ? (
                <span className="chip muted">Archived</span>
              ) : null}
              <span className="chip swatch-chip">
                <i
                  className="swatch"
                  style={{ background: container.colour }}
                  aria-hidden="true"
                />
                {container.colour}
              </span>
            </div>
          </div>
        </div>
        <div className="detail-actions">
          <button
            type="button"
            onClick={() =>
              onAskAi({
                id: container.id,
                name: container.name,
                type: "container",
              })
            }
          >
            <Sparkles aria-hidden="true" />
            Ask AI
          </button>
          <button
            type="button"
            aria-expanded={editing}
            onClick={() => setEditing(!editing)}
          >
            <Pencil aria-hidden="true" />
            Edit
          </button>
          <button
            type="button"
            disabled={busy || container.is_general}
            title={
              container.is_general ? "General cannot be archived." : undefined
            }
            onClick={toggleArchive}
          >
            {container.archived ? (
              <ArchiveRestore aria-hidden="true" />
            ) : (
              <Archive aria-hidden="true" />
            )}
            {container.archived ? "Restore" : "Archive"}
          </button>
          {!container.is_general ? (
            <button
              type="button"
              className="danger"
              onClick={() => setConfirmingDelete(true)}
            >
              <Trash2 aria-hidden="true" />
              Delete
            </button>
          ) : null}
        </div>
      </header>

      {confirmingDelete ? (
        <div
          className="delete-confirm"
          role="alertdialog"
          aria-label="Confirm permanent delete"
        >
          <p>
            <b>
              Delete {container.name}
              {scoped.length ? ` and ${scoped.length} items` : ""}?
            </b>{" "}
            This cannot be undone.
          </p>
          <div className="actions">
            <button
              type="button"
              className="danger"
              disabled={busy}
              onClick={onDelete}
            >
              Delete permanently
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setConfirmingDelete(false)}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      <div className="detail-meta">
        <ReviewState container={container} timezone={timezone} />
        <span>
          {scoped.length} {scoped.length === 1 ? "item" : "items"}
        </span>
        {tasks.total ? (
          <span>
            {tasks.done}/{tasks.total} tasks done
          </span>
        ) : null}
        {open ? <span>{open} open</span> : null}
      </div>

      {container.archived ? (
        <p className="notice">
          This Endeavour is archived. Restore it to bring it back into the
          sidebar.
        </p>
      ) : null}
      {error ? <p role="alert">{error}</p> : null}

      {editing ? (
        <div className="edit-form">
          <ContainerForm
            container={container}
            busy={busy}
            error={error}
            mutate={mutate}
            onDone={() => setEditing(false)}
            onCancel={() => setEditing(false)}
          />
        </div>
      ) : null}

      {container.why ? (
        <section className="detail-section">
          <h2>Why</h2>
          <p className="detail-description">{container.why}</p>
        </section>
      ) : null}

      {container.description ? (
        <section className="detail-section">
          <h2>Description</h2>
          <p className="detail-description">{container.description}</p>
        </section>
      ) : null}

      <section className="detail-section notes-section">
        <div className="section-head">
          <h2>
            Notes <span className="note-count">{noteCount}</span>
          </h2>
          {notesWritable ? (
            <button
              type="button"
              onClick={() =>
                onAddNote({ endeavourId: container.id, itemId: null })
              }
            >
              <Plus aria-hidden="true" />
              Add note
            </button>
          ) : null}
        </div>
        {notesError ? (
          <p className="muted">{notesError}</p>
        ) : notesLoading && !noteCount ? (
          <p className="muted">Loading notes…</p>
        ) : !noteCount ? (
          <p className="muted">No notes yet.</p>
        ) : (
          <div className="note-groups">
            {noteGroups.direct.length ? (
              <div className="note-group">
                <h3>Endeavour</h3>
                <NoteList
                  notes={noteGroups.direct}
                  containers={[container]}
                  items={items}
                  showArchived={showArchived}
                  onOpenNote={onOpenNote}
                />
              </div>
            ) : null}
            {noteGroups.groups.map((group) => (
              <div className="note-group" key={group.item.id}>
                <h3>{itemPath(items, group.item.id)}</h3>
                <NoteList
                  notes={group.notes}
                  containers={[container]}
                  items={items}
                  showArchived={showArchived}
                  onOpenNote={onOpenNote}
                />
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="detail-section">
        <div className="section-head">
          <h2>Items</h2>
          <button
            type="button"
            onClick={() =>
              onAddItem({
                endeavourId: container.id,
                parentId: null,
                parentKind: null,
                parentName: container.name,
                containerName: container.name,
              })
            }
          >
            <Plus aria-hidden="true" />
            Add item
          </button>
        </div>
        {rows.length ? (
          <div className="rows">
            {rows.map(({ item, depth }) => (
              <button
                type="button"
                key={item.id}
                className={`row tree-indent-${Math.min(depth, 2)}`}
                data-archived={item.archived || undefined}
                onClick={() => onSelectItem(item.id)}
              >
                <span className={`kind-badge kind-${item.kind}`}>
                  <KindIcon kind={item.kind} />
                </span>
                <span className="row-body">
                  <b>{item.name}</b>
                  <em>
                    {kindLabel(item.kind)} · {statusLabel(item.status)}
                    {item.kind === "commitment" && item.times_per_week
                      ? ` · ${item.checkin_dates.length}/${item.times_per_week} this week`
                      : ""}
                    {item.archived ? " · Archived" : ""}
                  </em>
                </span>
                <ChevronRight aria-hidden="true" />
              </button>
            ))}
          </div>
        ) : (
          <p className="muted">
            No items to show yet. Add a goal, project, task or commitment.
          </p>
        )}
      </section>
    </article>
  );
}

/** The selected item: details, editing, moving, links, progress and check-ins. */
export function ItemDetail({
  item,
  container,
  items,
  busy,
  error,
  timezone,
  showArchived,
  mutate,
  notes,
  notesError,
  notesLoading,
  notesWritable,
  onOpenNote,
  onAddNote,
  onSelectContainer,
  onSelectItem,
  onAddItem,
  onAskAi,
  onDelete,
  onArchived,
}: {
  item: Item;
  container: Endeavour;
  items: Item[];
  busy: boolean;
  error: string;
  timezone: string;
  showArchived: boolean;
  mutate: Mutate;
  notes: NoteSummary[];
  notesError: string;
  notesLoading: boolean;
  notesWritable: boolean;
  onOpenNote: (id: string) => void;
  onAddNote: (preset: NotePreset) => void;
  onSelectContainer: (id: string) => void;
  onSelectItem: (id: string) => void;
  onAddItem: (target: ItemTarget) => void;
  onAskAi: (target: {
    id: string;
    name: string;
    type: "container" | "item";
  }) => void;
  onDelete: () => void;
  onArchived: (parentId: string | null) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [moving, setMoving] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [draft, setDraft] = useState<ItemDraft>(() => itemDraft(item));
  const [parent, setParent] = useState(item.parent_item_id ?? "");
  const [linkTarget, setLinkTarget] = useState("");
  const [formError, setFormError] = useState("");
  const tree = useMemo(() => treeOf(items), [items]);

  useEffect(() => {
    setDraft(itemDraft(item));
    setParent(item.parent_item_id ?? "");
    setLinkTarget("");
    setFormError("");
  }, [item]);

  const trail = itemBreadcrumbs(items, item.id);
  const ancestors = trail.slice(0, -1);
  const tasks = itemTaskCounts(tree, item.id);
  const linked = item.linked_ids
    .map((id) => items.find((entry) => entry.id === id))
    .filter((entry): entry is Item => Boolean(entry));
  const candidates = items.filter(
    (entry) =>
      !entry.archived &&
      entry.endeavour_id === item.endeavour_id &&
      entry.id !== item.id &&
      !item.linked_ids.includes(entry.id),
  );
  const moveOptions = itemRows(tree, item.endeavour_id, false);
  const children = items
    .filter(
      (entry) =>
        entry.parent_item_id === item.id && (showArchived || !entry.archived),
    )
    .sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()));
  const childKinds = allowedChildKinds(item.kind) as Kind[];
  const itemNotes = useMemo(
    () => notesForItem(notes, item.id) as NoteSummary[],
    [notes, item.id],
  );

  const target = item.times_per_week ?? 0;
  const count = item.checkin_dates.length;
  const today = localDate(timezone);
  const checkedToday = item.checkin_dates.includes(today);
  const radius = 24;
  const circumference = 2 * Math.PI * radius;
  const filled = target ? Math.min(count / target, 1) : 0;

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = draft.name.trim();
    if (!name) {
      setFormError("Give the item a name.");
      return;
    }
    const changes: Record<string, unknown> = {};
    if (name !== item.name) changes.name = name;
    if (draft.description.trim() !== item.description)
      changes.description = draft.description.trim();
    if (draft.status !== item.status) changes.status = draft.status;
    if (Number(draft.priority) !== item.priority)
      changes.priority = Number(draft.priority);
    const due = dateValue(item.due_at);
    if (draft.due !== due)
      changes.due_at = draft.due ? `${draft.due}T00:00:00Z` : null;
    const targetAt = dateValue(item.target_at);
    if (draft.target !== targetAt)
      changes.target_at = draft.target ? `${draft.target}T00:00:00Z` : null;
    if (item.kind === "commitment") {
      const weekly = Number(draft.times);
      if (!Number.isInteger(weekly) || weekly < 1 || weekly > 7) {
        setFormError("Commitments need a weekly target between 1 and 7.");
        return;
      }
      if (weekly !== item.times_per_week) changes.times_per_week = weekly;
    }
    setFormError("");
    if (!Object.keys(changes).length) {
      setEditing(false);
      return;
    }
    const saved = await mutate("PATCH", `/api/items/${item.id}`, changes);
    if (saved) setEditing(false);
  }

  async function move(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const saved = await mutate("POST", `/api/items/${item.id}/move`, {
      parent_item_id: parent || null,
    });
    if (saved) setMoving(false);
  }

  async function toggleArchive() {
    const archiving = !item.archived;
    const saved = await mutate(
      "POST",
      `/api/items/${item.id}/${archiving ? "archive" : "restore"}`,
      {},
    );
    if (saved && archiving) onArchived(item.parent_item_id);
  }

  async function toggleCheckin() {
    await mutate(
      checkedToday ? "DELETE" : "POST",
      `/api/items/${item.id}/checkin`,
      {},
    );
  }

  async function addLink(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!linkTarget) return;
    const saved = await mutate("POST", `/api/items/${item.id}/links`, {
      target_id: linkTarget,
    });
    if (saved) setLinkTarget("");
  }

  return (
    <article className="detail" aria-labelledby="detail-title">
      <nav className="breadcrumbs" aria-label="Breadcrumb">
        <button type="button" onClick={() => onSelectContainer(container.id)}>
          {container.name}
        </button>
        {ancestors.map((crumb) => (
          <span key={crumb.id}>
            <ChevronRight aria-hidden="true" />
            <button type="button" onClick={() => onSelectItem(crumb.id)}>
              {crumb.name}
            </button>
          </span>
        ))}
      </nav>

      <header className="detail-head">
        <div className="detail-title">
          <span className={`kind-badge kind-${item.kind}`}>
            <KindIcon kind={item.kind} />
          </span>
          <div>
            <h1 id="detail-title">{item.name}</h1>
            <div className="chips">
              <span className="chip">{kindLabel(item.kind)}</span>
              <span
                className={`chip ${item.status === "done" ? "green" : item.status === "paused" ? "amber" : ""}`}
              >
                {statusLabel(item.status)}
              </span>
              {item.archived ? (
                <span className="chip muted">Archived</span>
              ) : null}
              <span className="chip swatch-chip">
                <i
                  className="swatch"
                  style={{ background: container.colour }}
                  aria-hidden="true"
                />
                {container.name}
              </span>
            </div>
          </div>
        </div>
        <div className="detail-actions">
          <button
            type="button"
            onClick={() =>
              onAskAi({ id: item.id, name: item.name, type: "item" })
            }
          >
            <Sparkles aria-hidden="true" />
            Ask AI
          </button>
          <button
            type="button"
            aria-expanded={editing}
            onClick={() => setEditing(!editing)}
          >
            <Pencil aria-hidden="true" />
            Edit
          </button>
          <button
            type="button"
            aria-expanded={moving}
            onClick={() => setMoving(!moving)}
          >
            <Move aria-hidden="true" />
            Move
          </button>
          <button type="button" disabled={busy} onClick={toggleArchive}>
            {item.archived ? (
              <ArchiveRestore aria-hidden="true" />
            ) : (
              <Archive aria-hidden="true" />
            )}
            {item.archived ? "Restore" : "Archive"}
          </button>
          <button
            type="button"
            className="danger"
            onClick={() => setConfirmingDelete(true)}
          >
            <Trash2 aria-hidden="true" />
            Delete
          </button>
        </div>
      </header>

      {confirmingDelete ? (
        <div
          className="delete-confirm"
          role="alertdialog"
          aria-label="Confirm permanent delete"
        >
          <p>
            <b>
              Delete {item.name}
              {itemDescendants(items, item.id).size
                ? ` and ${itemDescendants(items, item.id).size} descendants`
                : ""}
              ?
            </b>{" "}
            This cannot be undone.
          </p>
          <div className="actions">
            <button
              type="button"
              className="danger"
              disabled={busy}
              onClick={onDelete}
            >
              Delete permanently
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setConfirmingDelete(false)}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      <div className="detail-meta">
        {item.priority > 0 ? (
          <span>Priority · {priorities[item.priority]}</span>
        ) : null}
        {dayLabel(item.due_at) ? (
          <span>Due · {dayLabel(item.due_at)}</span>
        ) : null}
        {dayLabel(item.target_at) ? (
          <span>Target · {dayLabel(item.target_at)}</span>
        ) : null}
        {item.completed_at ? (
          <span>Completed · {dayLabel(item.completed_at)}</span>
        ) : null}
      </div>

      {item.archived ? (
        <p className="notice">
          This item is archived. Restore it to bring it back into the tree.
        </p>
      ) : null}

      {error ? <p role="alert">{error}</p> : null}
      {formError ? <p role="alert">{formError}</p> : null}

      {editing ? (
        <form className="edit-form" onSubmit={save}>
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
            <textarea
              value={draft.description}
              maxLength={2000}
              onChange={(event) =>
                setDraft({ ...draft, description: event.target.value })
              }
            />
          </label>
          <div className="field-row">
            <label>
              Status
              <select
                value={draft.status}
                onChange={(event) =>
                  setDraft({ ...draft, status: event.target.value as Status })
                }
              >
                <option value="active">Active</option>
                <option value="paused">Paused</option>
                {item.kind !== "commitment" ? (
                  <option value="done">Done</option>
                ) : null}
              </select>
            </label>
            <label>
              Priority
              <select
                value={draft.priority}
                onChange={(event) =>
                  setDraft({ ...draft, priority: event.target.value })
                }
              >
                {priorities.map((label, value) => (
                  <option key={label} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="field-row">
            {item.kind === "task" || item.kind === "milestone" ? (
              <label>
                Due date
                <input
                  type="date"
                  value={draft.due}
                  onChange={(event) =>
                    setDraft({ ...draft, due: event.target.value })
                  }
                />
              </label>
            ) : null}
            {item.kind === "goal" || item.kind === "project" ? (
              <label>
                Target date
                <input
                  type="date"
                  value={draft.target}
                  onChange={(event) =>
                    setDraft({ ...draft, target: event.target.value })
                  }
                />
              </label>
            ) : null}
            {item.kind === "commitment" ? (
              <label>
                Weekly target
                <select
                  value={draft.times}
                  onChange={(event) =>
                    setDraft({ ...draft, times: event.target.value })
                  }
                >
                  {[1, 2, 3, 4, 5, 6, 7].map((value) => (
                    <option key={value} value={value}>
                      {value} {value === 1 ? "day" : "days"} a week
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
          </div>
          <div className="actions">
            <button className="primary" type="submit" disabled={busy}>
              Save changes
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setDraft(itemDraft(item));
                setEditing(false);
                setFormError("");
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : null}

      {moving ? (
        <form className="move-form" onSubmit={move}>
          <label>
            Parent
            <select
              value={parent}
              onChange={(event) => setParent(event.target.value)}
            >
              <option value="" disabled={!canMoveItem(tree, item.id, null)}>
                No parent (top level)
              </option>
              {moveOptions
                .filter(({ item: option }) => option.id !== item.id)
                .map(({ item: option, depth }) => (
                  <option
                    key={option.id}
                    value={option.id}
                    disabled={!canMoveItem(tree, item.id, option.id)}
                  >
                    {`${"— ".repeat(depth)}${option.name}`}
                  </option>
                ))}
            </select>
          </label>
          <div className="actions">
            <button className="primary" type="submit" disabled={busy}>
              Move item
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setMoving(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : null}

      {item.kind === "commitment" ? (
        <section className="detail-section commitment">
          <h2>This week</h2>
          <div className="commit-head">
            <span className="ring" aria-hidden="true">
              <svg viewBox="0 0 56 56" aria-hidden="true">
                <circle className="bg" cx="28" cy="28" r={radius} />
                <circle
                  className="fg"
                  cx="28"
                  cy="28"
                  r={radius}
                  strokeDasharray={circumference}
                  strokeDashoffset={circumference - circumference * filled}
                />
              </svg>
              <b>
                {count}/{target}
              </b>
            </span>
            <div className="commit-body">
              <p className="commit-count">
                {count} of {target} check-ins this week
              </p>
              <p className="streak">
                <Flame aria-hidden="true" />
                {item.streak_weeks
                  ? `${item.streak_weeks} week streak`
                  : "No streak yet"}
              </p>
            </div>
          </div>
          <button
            type="button"
            className={checkedToday ? "secondary" : "primary"}
            aria-label={
              checkedToday
                ? `Undo today's check-in for ${item.name}`
                : `Check in today for ${item.name}`
            }
            disabled={busy || item.status === "paused" || item.archived}
            onClick={toggleCheckin}
          >
            {checkedToday ? (
              <X aria-hidden="true" />
            ) : (
              <Check aria-hidden="true" />
            )}
            {checkedToday ? "Undo today's check-in" : "Check in today"}
          </button>
          {item.status === "paused" ? (
            <p className="muted">
              Paused commitments do not accept check-ins. Resume this commitment
              to start a fresh streak.
            </p>
          ) : null}
          {item.recent_weeks.length ? (
            <ol className="weeks" aria-label="Last four weeks">
              {item.recent_weeks.map((week) => (
                <li
                  key={week.week_start}
                  className={week.met ? "week-cell met" : "week-cell missed"}
                >
                  <b>{shortDay(week.week_start)}</b>
                  <span>
                    {week.count} of {target}
                  </span>
                  <span>{week.met ? "Met" : "Missed"}</span>
                </li>
              ))}
            </ol>
          ) : null}
        </section>
      ) : null}

      <section className="detail-section">
        <h2>Progress</h2>
        {tasks.total ? (
          <>
            <p>
              {tasks.done} of {tasks.total} tasks done
            </p>
            <div
              className="progress"
              role="img"
              aria-label={`${tasks.done} of ${tasks.total} tasks done`}
            >
              <i
                style={{
                  width: `${Math.round((tasks.done / tasks.total) * 100)}%`,
                }}
              />
            </div>
          </>
        ) : (
          <p className="muted">No tasks in this branch yet.</p>
        )}
      </section>

      {item.description ? (
        <section className="detail-section">
          <h2>Description</h2>
          <p className="detail-description">{item.description}</p>
        </section>
      ) : null}

      <section className="detail-section notes-section">
        <div className="section-head">
          <h2>
            Notes <span className="note-count">{itemNotes.length}</span>
          </h2>
          {notesWritable ? (
            <button
              type="button"
              onClick={() =>
                onAddNote({
                  endeavourId: item.endeavour_id,
                  itemId: item.id,
                })
              }
            >
              <Plus aria-hidden="true" />
              Add note
            </button>
          ) : null}
        </div>
        {notesError ? (
          <p className="muted">{notesError}</p>
        ) : notesLoading && !itemNotes.length ? (
          <p className="muted">Loading notes…</p>
        ) : !itemNotes.length ? (
          <p className="muted">No notes yet.</p>
        ) : (
          <NoteList
            notes={itemNotes}
            containers={[container]}
            items={items}
            showArchived={showArchived}
            onOpenNote={onOpenNote}
          />
        )}
      </section>

      {childKinds.length ? (
        <section className="detail-section">
          <div className="section-head">
            <h2>Children</h2>
            <button
              type="button"
              onClick={() =>
                onAddItem({
                  endeavourId: item.endeavour_id,
                  parentId: item.id,
                  parentKind: item.kind,
                  parentName: item.name,
                  containerName: container.name,
                })
              }
            >
              <Plus aria-hidden="true" />
              Add child
            </button>
          </div>
          {children.length ? (
            <div className="rows">
              {children.map((child) => (
                <button
                  type="button"
                  key={child.id}
                  className="row"
                  data-archived={child.archived || undefined}
                  onClick={() => onSelectItem(child.id)}
                >
                  <span className={`kind-badge kind-${child.kind}`}>
                    <KindIcon kind={child.kind} />
                  </span>
                  <span className="row-body">
                    <b>{child.name}</b>
                    <em>
                      {kindLabel(child.kind)} · {statusLabel(child.status)}
                      {child.archived ? " · Archived" : ""}
                    </em>
                  </span>
                  <ChevronRight aria-hidden="true" />
                </button>
              ))}
            </div>
          ) : (
            <p className="muted">
              No children yet. Add a {childKinds.map(kindLabel).join(" or ")}.
            </p>
          )}
        </section>
      ) : (
        <section className="detail-section">
          <h2>Children</h2>
          <p className="muted">
            {kindLabel(item.kind)}s cannot contain other items.
          </p>
        </section>
      )}

      <section className="detail-section">
        <h2>Links</h2>
        {linked.length ? (
          <div className="rows">
            {linked.map((entry) => (
              <div className="row" key={entry.id}>
                <span className={`kind-badge kind-${entry.kind}`}>
                  <KindIcon kind={entry.kind} />
                </span>
                <button
                  type="button"
                  className="row-body link-open"
                  onClick={() => onSelectItem(entry.id)}
                >
                  <b>{entry.name}</b>
                  <em>{kindLabel(entry.kind)}</em>
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={`Remove link to ${entry.name}`}
                  disabled={busy}
                  onClick={() =>
                    mutate(
                      "DELETE",
                      `/api/items/${item.id}/links/${entry.id}`,
                      {},
                    )
                  }
                >
                  <X aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <p className="muted">No links yet.</p>
        )}
        {candidates.length ? (
          <form className="link-form" onSubmit={addLink}>
            <label>
              Link to another item
              <select
                value={linkTarget}
                onChange={(event) => setLinkTarget(event.target.value)}
              >
                <option value="">Choose an item…</option>
                {candidates.map((entry) => (
                  <option key={entry.id} value={entry.id}>
                    {entry.name}
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" disabled={busy || !linkTarget}>
              <Link aria-hidden="true" />
              Add link
            </button>
          </form>
        ) : (
          <p className="muted">
            No other items in this Endeavour to link to yet.
          </p>
        )}
      </section>
    </article>
  );
}
