"use client";
import {
  CalendarDays,
  FileCheck2,
  MapPin,
  Pencil,
  Plane,
  Plus,
  Search,
  Trash2,
  Users,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type {
  ChecklistItem,
  ItineraryItem,
  Trip,
  TripKind,
  TripStatus,
  VisaStatus,
} from "./travel-types";

type Reload = () => Promise<void>;

async function responseError(response: Response, fallback: string) {
  try {
    const body = (await response.json()) as { detail?: string };
    if (typeof body.detail === "string" && body.detail.trim())
      return body.detail;
  } catch {}
  return fallback;
}

const VISA_LABELS: Record<VisaStatus, string> = {
  not_needed: "No visa",
  not_started: "Visa not started",
  submitted: "Visa submitted",
  approved: "Visa approved",
};

function daysUntil(value: string | null) {
  if (!value) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const target = new Date(`${value}T00:00:00`);
  return Math.round((target.getTime() - today.getTime()) / 86400000);
}

function dateParts(value: string | null) {
  if (!value) return { day: "—", month: "TBD" };
  const date = new Date(`${value}T12:00:00`);
  return {
    day: new Intl.DateTimeFormat("en-GB", { day: "2-digit" }).format(date),
    month: new Intl.DateTimeFormat("en-GB", {
      month: "short",
      year: "numeric",
    }).format(date),
  };
}

function addId(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export function useTravel() {
  const [data, setData] = useState<Trip[] | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/travel/trips", { cache: "no-store" });
      if (!response.ok) throw new Error();
      const rows = (await response.json()) as Trip[];
      if (!Array.isArray(rows)) throw new Error();
      setData(rows);
    } catch {
      setData(null);
      setError("Travel is unavailable. Check the local services.");
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  return { data, error, loading, reload: load };
}

function TripDialog({
  trip,
  onClose,
  onSaved,
}: {
  trip?: Trip;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [name, setName] = useState(trip?.name ?? "");
  const [destination, setDestination] = useState(trip?.destination ?? "");
  const [start, setStart] = useState(trip?.start_date ?? "");
  const [end, setEnd] = useState(trip?.end_date ?? "");
  const [status, setStatus] = useState<TripStatus>(trip?.status ?? "planned");
  const [kind, setKind] = useState<TripKind>(trip?.kind ?? "trip");
  const [travelers, setTravelers] = useState(trip?.travelers ?? "");
  const [visa, setVisa] = useState<VisaStatus>(
    trip?.visa_status ?? "not_needed",
  );
  const [notes, setNotes] = useState(trip?.notes ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(
        trip ? `/api/travel/trips/${trip.id}` : "/api/travel/trips",
        {
          method: trip ? "PATCH" : "POST",
          headers: {
            "Content-Type": "application/json",
            "X-HQ-Request": "1",
          },
          body: JSON.stringify({
            name,
            destination,
            start_date: start || null,
            end_date: end || null,
            status,
            kind,
            travelers,
            visa_status: kind === "social" ? "not_needed" : visa,
            notes,
          }),
        },
      );
      if (!response.ok) {
        setError(await responseError(response, "Plan was not saved."));
        return;
      }
      await onSaved();
      onClose();
    } catch {
      setError("Plan was not saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      open
      className="travel-dialog"
      aria-label={trip ? "Edit plan" : "New plan"}
    >
      <form onSubmit={save}>
        <div className="dialog-head">
          <b>{trip ? "Edit plan" : "New plan"}</b>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close"
            onClick={onClose}
          >
            ×
          </button>
        </div>
        <div className="travel-form-row">
          <label>
            Plan type
            <select
              value={kind}
              onChange={(event) => setKind(event.target.value as TripKind)}
            >
              <option value="trip">Trip</option>
              <option value="social">Social plan</option>
            </select>
          </label>
          <label>
            Status
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value as TripStatus)}
            >
              <option value="planned">Planned</option>
              <option value="active">Active</option>
              <option value="done">Done</option>
            </select>
          </label>
        </div>
        <label>
          Name
          <input
            value={name}
            maxLength={100}
            required
            placeholder={
              kind === "social" ? "Birthday dinner" : "Lisbon in May"
            }
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <label>
          Destination or venue
          <input
            value={destination}
            maxLength={160}
            placeholder={
              kind === "social" ? "The Barbican" : "Lisbon, Portugal"
            }
            onChange={(event) => setDestination(event.target.value)}
          />
        </label>
        <div className="travel-form-row">
          <label>
            Start
            <input
              type="date"
              value={start}
              onChange={(event) => setStart(event.target.value)}
            />
          </label>
          <label>
            End
            <input
              type="date"
              value={end}
              onChange={(event) => setEnd(event.target.value)}
            />
          </label>
        </div>
        <div className="travel-form-row">
          <label>
            Travellers
            <input
              value={travelers}
              maxLength={160}
              placeholder="Toni, Sam"
              onChange={(event) => setTravelers(event.target.value)}
            />
          </label>
          {kind === "trip" ? (
            <label>
              Visa
              <select
                value={visa}
                onChange={(event) => setVisa(event.target.value as VisaStatus)}
              >
                <option value="not_needed">No visa needed</option>
                <option value="not_started">Not started</option>
                <option value="submitted">Submitted</option>
                <option value="approved">Approved</option>
              </select>
            </label>
          ) : (
            <span />
          )}
        </div>
        <label>
          Notes
          <textarea
            value={notes}
            maxLength={2000}
            rows={3}
            placeholder="What matters about this plan?"
            onChange={(event) => setNotes(event.target.value)}
          />
        </label>
        {error ? <p role="alert">{error}</p> : null}
        <div className="travel-form-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : "Save plan"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

function TripPlanner({
  trip,
  onClose,
  onSaved,
}: {
  trip: Trip;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [documents, setDocuments] = useState<ChecklistItem[]>(
    trip.documents ?? [],
  );
  const [itinerary, setItinerary] = useState<ItineraryItem[]>(
    trip.itinerary ?? [],
  );
  const [newDocument, setNewDocument] = useState("");
  const [newDay, setNewDay] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newNote, setNewNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function toggleDocument(id: string) {
    setDocuments((rows) =>
      rows.map((item) =>
        item.id === id ? { ...item, done: !item.done } : item,
      ),
    );
  }

  function addDocument() {
    if (!newDocument.trim()) return;
    setDocuments((rows) => [
      ...rows,
      { id: addId("doc"), label: newDocument.trim(), done: false },
    ]);
    setNewDocument("");
  }

  function addItinerary() {
    if (!newTitle.trim()) return;
    setItinerary((rows) => [
      ...rows,
      {
        id: addId("day"),
        day: newDay.trim(),
        title: newTitle.trim(),
        note: newNote.trim(),
      },
    ]);
    setNewDay("");
    setNewTitle("");
    setNewNote("");
  }

  async function save() {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`/api/travel/trips/${trip.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
        body: JSON.stringify({ documents, itinerary }),
      });
      if (!response.ok) {
        setError(await responseError(response, "Planner was not saved."));
        return;
      }
      await onSaved();
      onClose();
    } catch {
      setError("Planner was not saved.");
    } finally {
      setBusy(false);
    }
  }

  const done = documents.filter((item) => item.done).length;

  return (
    <dialog open className="travel-dialog wide" aria-label="Plan this trip">
      <div className="dialog-head travel-planner-head">
        <div>
          <b>{trip.name}</b>
          <small className="travel-dialog-sub">
            {trip.destination || "Plan"} · {done}/{documents.length} documents
          </small>
        </div>
        <button
          type="button"
          className="icon-btn"
          aria-label="Close"
          onClick={onClose}
        >
          ×
        </button>
      </div>
      <div className="trip-planner">
        <section className="trip-plan-section">
          <header>
            <span>
              <FileCheck2 aria-hidden="true" /> Documents
            </span>
            <b>{documents.length ? `${done}/${documents.length}` : "Empty"}</b>
          </header>
          <div className="trip-doc-list">
            {documents.map((item) => (
              <label key={item.id} className="trip-doc">
                <input
                  type="checkbox"
                  checked={item.done}
                  onChange={() => toggleDocument(item.id)}
                />
                <span>{item.label}</span>
                <button
                  type="button"
                  aria-label={`Remove ${item.label}`}
                  onClick={() =>
                    setDocuments((rows) =>
                      rows.filter((row) => row.id !== item.id),
                    )
                  }
                >
                  <X aria-hidden="true" />
                </button>
              </label>
            ))}
          </div>
          <div className="trip-add-row">
            <input
              value={newDocument}
              placeholder="Add a document or task"
              onChange={(event) => setNewDocument(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  addDocument();
                }
              }}
            />
            <button type="button" className="secondary" onClick={addDocument}>
              <Plus aria-hidden="true" /> Add
            </button>
          </div>
        </section>

        <section className="trip-plan-section">
          <header>
            <span>
              <CalendarDays aria-hidden="true" /> Itinerary
            </span>
            <b>{itinerary.length || "Empty"}</b>
          </header>
          <div className="trip-itinerary">
            {itinerary.map((item) => (
              <div key={item.id} className="trip-itinerary-row">
                <span>{item.day || "—"}</span>
                <div>
                  <b>{item.title}</b>
                  {item.note ? <small>{item.note}</small> : null}
                </div>
                <button
                  type="button"
                  aria-label={`Remove ${item.title}`}
                  onClick={() =>
                    setItinerary((rows) =>
                      rows.filter((row) => row.id !== item.id),
                    )
                  }
                >
                  <X aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>
          <div className="trip-itinerary-form">
            <input
              value={newDay}
              placeholder="Day 1"
              onChange={(event) => setNewDay(event.target.value)}
            />
            <input
              value={newTitle}
              placeholder="What happens"
              onChange={(event) => setNewTitle(event.target.value)}
            />
            <input
              value={newNote}
              placeholder="Time, booking, note"
              onChange={(event) => setNewNote(event.target.value)}
            />
            <button type="button" className="secondary" onClick={addItinerary}>
              <Plus aria-hidden="true" /> Add
            </button>
          </div>
        </section>
      </div>
      {error ? <p role="alert">{error}</p> : null}
      <div className="travel-form-actions travel-planner-actions">
        <button type="button" onClick={onClose} disabled={busy}>
          Cancel
        </button>
        <button
          type="button"
          className="primary"
          onClick={() => void save()}
          disabled={busy}
        >
          {busy ? "Saving…" : "Save planner"}
        </button>
      </div>
    </dialog>
  );
}

export function TravelPage({
  data,
  error,
  loading,
  reload,
}: {
  data: Trip[] | null;
  error: string;
  loading: boolean;
  reload: Reload;
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | TripKind>("all");
  const [dialog, setDialog] = useState<{ trip?: Trip } | null>(null);
  const [planner, setPlanner] = useState<Trip | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const trips = data ?? [];
  const term = query.trim().toLowerCase();
  const inFilter =
    filter === "all" ? trips : trips.filter((trip) => trip.kind === filter);
  const matches = term
    ? inFilter.filter((trip) =>
        [
          trip.name,
          trip.destination,
          trip.notes,
          trip.status,
          trip.travelers,
          ...trip.documents.map((item) => item.label),
          ...trip.itinerary.map((item) => `${item.day} ${item.title}`),
        ]
          .join(" ")
          .toLowerCase()
          .includes(term),
      )
    : inFilter;
  const upcoming = trips.filter(
    (trip) => trip.status !== "done" && trip.start_date,
  ).length;
  const social = trips.filter((trip) => trip.kind === "social").length;
  const docsOutstanding = trips.reduce(
    (sum, trip) => sum + trip.documents.filter((item) => !item.done).length,
    0,
  );
  const nextTrip = trips
    .filter((trip) => trip.start_date && trip.status !== "done")
    .sort((a, b) => (a.start_date ?? "").localeCompare(b.start_date ?? ""))[0];

  async function updateStatus(trip: Trip, status: TripStatus) {
    setBusy(true);
    setActionError("");
    try {
      const response = await fetch(`/api/travel/trips/${trip.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
        body: JSON.stringify({ status }),
      });
      if (!response.ok) throw new Error();
      await reload();
    } catch {
      setActionError("Plan was not updated.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setBusy(true);
    setActionError("");
    try {
      const response = await fetch(`/api/travel/trips/${id}`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
      });
      if (!response.ok) throw new Error();
      await reload();
      setConfirming(null);
    } catch {
      setActionError("Plan was not deleted.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="travel-page">
      <div className="page-head travel-head">
        <div>
          <p className="eyebrow">Trips · Social · Places</p>
          <h1>Life & Travel</h1>
          <p>Plans, itineraries and the documents that get you there.</p>
        </div>
        <button type="button" className="primary" onClick={() => setDialog({})}>
          <Plus aria-hidden="true" /> New plan
        </button>
      </div>

      <div className="travel-summary">
        <div>
          <span>Upcoming</span>
          <b>{upcoming}</b>
          <small>plans with a date</small>
        </div>
        <div>
          <span>Social</span>
          <b>{social}</b>
          <small>plans with people</small>
        </div>
        <div>
          <span>Documents</span>
          <b>{docsOutstanding}</b>
          <small>still to tick off</small>
        </div>
        <div>
          <span>Next</span>
          <b>{nextTrip ? (daysUntil(nextTrip.start_date) ?? "—") : "—"}</b>
          <small>{nextTrip ? nextTrip.name : "Nothing booked"}</small>
        </div>
      </div>

      <div className="travel-toolbar">
        <div className="notes-search">
          <Search aria-hidden="true" />
          <input
            aria-label="Search plans"
            placeholder="Search plans, places or documents…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
        <fieldset className="travel-filters" aria-label="Filter plans">
          {[
            ["all", "All"],
            ["trip", "Trips"],
            ["social", "Social"],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={filter === value}
              onClick={() => setFilter(value as "all" | TripKind)}
            >
              {label}
            </button>
          ))}
        </fieldset>
        <span className="notes-count">{matches.length} plans</span>
      </div>

      {loading ? (
        <p role="status" className="knowledge-state">
          Loading plans…
        </p>
      ) : error ? (
        <section className="empty knowledge-state">
          <h2>Travel is unavailable</h2>
          <p>{error}</p>
          <button
            type="button"
            className="primary"
            onClick={() => void reload()}
          >
            Try again
          </button>
        </section>
      ) : matches.length ? (
        <div className="travel-list">
          {matches.map((trip) => {
            const date = dateParts(trip.start_date);
            const docs = trip.documents ?? [];
            const itinerary = trip.itinerary ?? [];
            const docsDone = docs.filter((item) => item.done).length;
            const next = itinerary[0];
            const days = daysUntil(trip.start_date);
            return (
              <article
                key={trip.id}
                className="travel-trip"
                data-kind={trip.kind}
              >
                <div className="travel-trip-top">
                  <span className="travel-kind">
                    {trip.kind === "social" ? (
                      <Users aria-hidden="true" />
                    ) : (
                      <Plane aria-hidden="true" />
                    )}
                    {trip.kind === "social" ? "Social plan" : "Trip"}
                  </span>
                  <span className="travel-countdown">
                    {trip.status === "done"
                      ? "Done"
                      : days == null
                        ? "No date"
                        : days < 0
                          ? `${Math.abs(days)} days ago`
                          : days === 0
                            ? "Today"
                            : `In ${days} days`}
                  </span>
                </div>
                <header>
                  <div>
                    <h2>{trip.name}</h2>
                    <p>
                      <MapPin aria-hidden="true" />
                      {trip.destination || "No destination"}
                      {trip.travelers ? ` · ${trip.travelers}` : ""}
                    </p>
                  </div>
                  <div className="travel-actions">
                    <select
                      aria-label={`Status for ${trip.name}`}
                      value={trip.status}
                      disabled={busy}
                      onChange={(event) =>
                        void updateStatus(
                          trip,
                          event.target.value as TripStatus,
                        )
                      }
                    >
                      <option value="planned">Planned</option>
                      <option value="active">Active</option>
                      <option value="done">Done</option>
                    </select>
                    <button type="button" onClick={() => setPlanner(trip)}>
                      <CalendarDays aria-hidden="true" /> Plan
                    </button>
                    <button type="button" onClick={() => setDialog({ trip })}>
                      <Pencil aria-hidden="true" /> Edit
                    </button>
                    {confirming === trip.id ? (
                      <>
                        <button
                          type="button"
                          className="danger"
                          disabled={busy}
                          onClick={() => void remove(trip.id)}
                        >
                          Confirm
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirming(null)}
                          disabled={busy}
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        className="icon-btn"
                        aria-label={`Delete ${trip.name}`}
                        onClick={() => setConfirming(trip.id)}
                      >
                        <Trash2 aria-hidden="true" />
                      </button>
                    )}
                  </div>
                </header>
                <div className="travel-trip-body">
                  <div className="travel-date-tile">
                    <b>{date.day}</b>
                    <span>{date.month}</span>
                  </div>
                  <div className="travel-trip-details">
                    <div className="travel-progress-row">
                      <span>
                        <FileCheck2 aria-hidden="true" /> Documents
                      </span>
                      <b>
                        {docsDone}/{docs.length}
                      </b>
                    </div>
                    <div className="travel-progress">
                      <i
                        style={{
                          width: `${docs.length ? (docsDone / docs.length) * 100 : 0}%`,
                        }}
                      />
                    </div>
                    <div className="travel-trip-meta">
                      {trip.kind === "trip" ? (
                        <span data-visa={trip.visa_status}>
                          {VISA_LABELS[trip.visa_status]}
                        </span>
                      ) : null}
                      {next ? (
                        <span>
                          <CalendarDays aria-hidden="true" />{" "}
                          {next.day || "Next"}: {next.title}
                        </span>
                      ) : (
                        <span>No itinerary yet</span>
                      )}
                    </div>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <section className="empty knowledge-state">
          <h2>No plans here yet</h2>
          <p>Start with a trip, a social plan, or a document checklist.</p>
          <button
            type="button"
            className="primary"
            onClick={() => setDialog({})}
          >
            <Plus aria-hidden="true" /> New plan
          </button>
        </section>
      )}

      {actionError ? <p role="alert">{actionError}</p> : null}
      {dialog ? (
        <TripDialog
          trip={dialog.trip}
          onClose={() => setDialog(null)}
          onSaved={reload}
        />
      ) : null}
      {planner ? (
        <TripPlanner
          trip={planner}
          onClose={() => setPlanner(null)}
          onSaved={reload}
        />
      ) : null}
    </section>
  );
}
