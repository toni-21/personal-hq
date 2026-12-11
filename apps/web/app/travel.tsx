"use client";
import { Plane, Plus, Search, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type { Trip, TripStatus } from "./travel-types";

type Reload = () => Promise<void>;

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
            notes,
          }),
        },
      );
      if (!response.ok) {
        setError("Trip was not saved.");
        return;
      }
      await onSaved();
      onClose();
    } catch {
      setError("Trip was not saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      open
      className="travel-dialog"
      aria-label={trip ? "Edit trip" : "New trip"}
    >
      <form onSubmit={save}>
        <div className="dialog-head">
          <b>{trip ? "Edit trip" : "New trip"}</b>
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
          Name
          <input
            value={name}
            maxLength={100}
            required
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label>
          Destination
          <input
            value={destination}
            maxLength={160}
            onChange={(e) => setDestination(e.target.value)}
          />
        </label>
        <div className="travel-form-row">
          <label>
            Start
            <input
              type="date"
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          </label>
          <label>
            End
            <input
              type="date"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
        </div>
        <label>
          Status
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as TripStatus)}
          >
            <option value="planned">Planned</option>
            <option value="active">Active</option>
            <option value="done">Done</option>
          </select>
        </label>
        <label>
          Notes
          <textarea
            value={notes}
            maxLength={2000}
            rows={3}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>
        {error ? <p role="alert">{error}</p> : null}
        <div className="travel-form-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : "Save trip"}
          </button>
        </div>
      </form>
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
  const [dialog, setDialog] = useState<{ trip?: Trip } | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const trips = data ?? [];
  const term = query.trim().toLowerCase();
  const matches = term
    ? trips.filter((trip) =>
        [trip.name, trip.destination, trip.notes, trip.status]
          .join(" ")
          .toLowerCase()
          .includes(term),
      )
    : trips;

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
      setActionError("Trip was not updated.");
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
      setActionError("Trip was not deleted.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="travel-page">
      <div className="page-head travel-head">
        <div>
          <p className="eyebrow">Trips · Places</p>
          <h1>Life & Travel</h1>
          <p>Trips, places and plans.</p>
        </div>
        <button type="button" className="primary" onClick={() => setDialog({})}>
          <Plus aria-hidden="true" /> Add trip
        </button>
      </div>

      <div className="travel-toolbar">
        <div className="notes-search">
          <Search aria-hidden="true" />
          <input
            aria-label="Search trips"
            placeholder="Search trips…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <span className="notes-count">{matches.length} trips</span>
      </div>

      {loading ? (
        <p role="status" className="knowledge-state">
          Loading trips…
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
          {matches.map((trip) => (
            <article key={trip.id} className="travel-trip">
              <header>
                <div>
                  <h2>
                    <Plane aria-hidden="true" /> {trip.name}
                  </h2>
                  <p>
                    {trip.destination || "No destination"}
                    {trip.start_date ? ` · ${trip.start_date}` : ""}
                    {trip.end_date ? ` → ${trip.end_date}` : ""}
                  </p>
                </div>
                <div className="travel-actions">
                  <select
                    aria-label={`Status for ${trip.name}`}
                    value={trip.status}
                    disabled={busy}
                    onChange={(e) =>
                      void updateStatus(trip, e.target.value as TripStatus)
                    }
                  >
                    <option value="planned">Planned</option>
                    <option value="active">Active</option>
                    <option value="done">Done</option>
                  </select>
                  <button type="button" onClick={() => setDialog({ trip })}>
                    Edit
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
              {trip.notes ? <p className="travel-notes">{trip.notes}</p> : null}
            </article>
          ))}
        </div>
      ) : (
        <section className="empty knowledge-state">
          <h2>{query ? "No matching trips" : "No trips yet"}</h2>
          <p>{query ? "Try a different word." : "Add a trip or place."}</p>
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
    </section>
  );
}
