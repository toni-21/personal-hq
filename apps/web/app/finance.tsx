"use client";
import { Plus, Search, Trash2, Wallet } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type { EntryKind, FinanceData, Goal } from "./finance-types";

type Reload = () => Promise<void>;

function money(value: number) {
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency: "GBP",
  }).format(value);
}

export function useFinance() {
  const [data, setData] = useState<FinanceData | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/finance", { cache: "no-store" });
      if (!response.ok) throw new Error();
      setData((await response.json()) as FinanceData);
    } catch {
      setData(null);
      setError("Finance is unavailable. Check the local services.");
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  return { data, error, loading, reload: load };
}

function EntryDialog({
  onClose,
  onSaved,
}: {
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [kind, setKind] = useState<EntryKind>("expense");
  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState("");
  const [note, setNote] = useState("");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/finance/entries", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
        body: JSON.stringify({
          kind,
          amount: Number(amount),
          category,
          note,
          occurred_on: date,
        }),
      });
      if (!response.ok) {
        setError("Entry was not saved.");
        return;
      }
      await onSaved();
      onClose();
    } catch {
      setError("Entry was not saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog open className="finance-dialog" aria-label="New finance entry">
      <form onSubmit={save}>
        <div className="dialog-head">
          <b>New entry</b>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close"
            onClick={onClose}
          >
            ×
          </button>
        </div>
        <div className="finance-form-row">
          <label>
            Kind
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value as EntryKind)}
            >
              <option value="expense">Expense</option>
              <option value="income">Income</option>
              <option value="saving">Saving</option>
            </select>
          </label>
          <label>
            Amount
            <input
              type="number"
              min="0.01"
              step="0.01"
              value={amount}
              required
              onChange={(e) => setAmount(e.target.value)}
            />
          </label>
        </div>
        <div className="finance-form-row">
          <label>
            Category
            <input
              value={category}
              maxLength={60}
              onChange={(e) => setCategory(e.target.value)}
            />
          </label>
          <label>
            Date
            <input
              type="date"
              value={date}
              required
              onChange={(e) => setDate(e.target.value)}
            />
          </label>
        </div>
        <label>
          Note
          <input
            value={note}
            maxLength={2000}
            onChange={(e) => setNote(e.target.value)}
          />
        </label>
        {error ? <p role="alert">{error}</p> : null}
        <div className="finance-form-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : "Add entry"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

function BudgetDialog({
  onClose,
  onSaved,
}: {
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [category, setCategory] = useState("");
  const [limit, setLimit] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/finance/budgets", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
        body: JSON.stringify({ category, monthly_limit: Number(limit) }),
      });
      if (!response.ok) {
        setError("Budget was not saved. A category may already exist.");
        return;
      }
      await onSaved();
      onClose();
    } catch {
      setError("Budget was not saved.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog open className="finance-dialog" aria-label="New budget">
      <form onSubmit={save}>
        <div className="dialog-head">
          <b>New monthly budget</b>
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
          Category
          <input
            value={category}
            maxLength={60}
            required
            onChange={(e) => setCategory(e.target.value)}
          />
        </label>
        <label>
          Monthly limit
          <input
            type="number"
            min="0.01"
            step="0.01"
            value={limit}
            required
            onChange={(e) => setLimit(e.target.value)}
          />
        </label>
        {error ? <p role="alert">{error}</p> : null}
        <div className="finance-form-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : "Add budget"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

function GoalDialog({
  goal,
  onClose,
  onSaved,
}: {
  goal?: Goal;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [name, setName] = useState(goal?.name ?? "");
  const [target, setTarget] = useState(String(goal?.target_amount ?? ""));
  const [saved, setSaved] = useState(String(goal?.saved_amount ?? 0));
  const [date, setDate] = useState(goal?.target_date ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(
        goal ? `/api/finance/goals/${goal.id}` : "/api/finance/goals",
        {
          method: goal ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
          body: JSON.stringify({
            name,
            target_amount: Number(target),
            saved_amount: Number(saved),
            target_date: date || null,
          }),
        },
      );
      if (!response.ok) {
        setError("Goal was not saved.");
        return;
      }
      await onSaved();
      onClose();
    } catch {
      setError("Goal was not saved.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      open
      className="finance-dialog"
      aria-label={goal ? "Edit savings goal" : "New savings goal"}
    >
      <form onSubmit={save}>
        <div className="dialog-head">
          <b>{goal ? "Edit savings goal" : "New savings goal"}</b>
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
            maxLength={80}
            required
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <div className="finance-form-row">
          <label>
            Target
            <input
              type="number"
              min="0.01"
              step="0.01"
              value={target}
              required
              onChange={(e) => setTarget(e.target.value)}
            />
          </label>
          <label>
            Saved
            <input
              type="number"
              min="0"
              step="0.01"
              value={saved}
              required
              onChange={(e) => setSaved(e.target.value)}
            />
          </label>
        </div>
        <label>
          Target date
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </label>
        {error ? <p role="alert">{error}</p> : null}
        <div className="finance-form-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : "Save goal"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

export function FinancePage({
  data,
  error,
  loading,
  reload,
}: {
  data: FinanceData | null;
  error: string;
  loading: boolean;
  reload: Reload;
}) {
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7));
  const [query, setQuery] = useState("");
  const [entryOpen, setEntryOpen] = useState(false);
  const [budgetOpen, setBudgetOpen] = useState(false);
  const [goalOpen, setGoalOpen] = useState<{ goal?: Goal } | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);

  const entries = (data?.entries ?? []).filter((entry) =>
    entry.occurred_on.startsWith(month),
  );
  const budgets = data?.budgets ?? [];
  const goals = data?.goals ?? [];
  const income = entries
    .filter((e) => e.kind === "income")
    .reduce((s, e) => s + e.amount, 0);
  const expenses = entries
    .filter((e) => e.kind === "expense")
    .reduce((s, e) => s + e.amount, 0);
  const saved = entries
    .filter((e) => e.kind === "saving")
    .reduce((s, e) => s + e.amount, 0);
  const term = query.trim().toLowerCase();
  const matches = term
    ? entries.filter((entry) =>
        [entry.category, entry.note, entry.kind]
          .join(" ")
          .toLowerCase()
          .includes(term),
      )
    : entries;

  async function remove(path: string, key: string) {
    setBusy(true);
    setActionError("");
    try {
      const response = await fetch(path, {
        method: "DELETE",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
      });
      if (!response.ok) throw new Error();
      await reload();
      setConfirming(null);
    } catch {
      setActionError("That item was not deleted.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="finance-page">
      <div className="page-head finance-head">
        <div>
          <p className="eyebrow">Finance</p>
          <h1>Finance</h1>
          <p>Spending, budgets and savings goals.</p>
        </div>
        <div className="finance-actions">
          <button
            type="button"
            className="primary"
            onClick={() => setEntryOpen(true)}
          >
            <Plus aria-hidden="true" /> Add entry
          </button>
          <button type="button" onClick={() => setBudgetOpen(true)}>
            Add budget
          </button>
          <button type="button" onClick={() => setGoalOpen({})}>
            Add goal
          </button>
        </div>
      </div>

      <div className="finance-summary">
        <label className="finance-month">
          Month
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
          />
        </label>
        <div>
          <small>Income</small>
          <b>{money(income)}</b>
        </div>
        <div>
          <small>Expenses</small>
          <b>{money(expenses)}</b>
        </div>
        <div>
          <small>Saved</small>
          <b>{money(saved)}</b>
        </div>
        <div>
          <small>Unallocated</small>
          <b>{money(income - expenses - saved)}</b>
        </div>
      </div>

      <div className="finance-toolbar">
        <div className="notes-search">
          <Search aria-hidden="true" />
          <input
            aria-label="Search entries"
            placeholder="Search entries…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <span className="notes-count">{matches.length} entries</span>
      </div>

      {loading ? (
        <p role="status" className="knowledge-state">
          Loading finance…
        </p>
      ) : error ? (
        <section className="empty knowledge-state">
          <h2>Finance is unavailable</h2>
          <p>{error}</p>
          <button
            type="button"
            className="primary"
            onClick={() => void reload()}
          >
            Try again
          </button>
        </section>
      ) : (
        <div className="finance-grid">
          <section className="finance-panel">
            <header>
              <h2>Entries</h2>
              <span>{matches.length}</span>
            </header>
            {matches.length ? (
              <ul className="finance-list">
                {matches.map((entry) => (
                  <li key={entry.id}>
                    <div>
                      <b>
                        {entry.kind === "expense" ? "−" : "+"}
                        {money(entry.amount)}
                      </b>
                      <small>
                        {entry.category || "Uncategorised"} ·{" "}
                        {entry.occurred_on}
                        {entry.note ? ` · ${entry.note}` : ""}
                      </small>
                    </div>
                    {confirming === `entry:${entry.id}` ? (
                      <>
                        <button
                          type="button"
                          className="danger"
                          disabled={busy}
                          onClick={() =>
                            void remove(
                              `/api/finance/entries/${entry.id}`,
                              `entry:${entry.id}`,
                            )
                          }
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
                        aria-label="Delete entry"
                        onClick={() => setConfirming(`entry:${entry.id}`)}
                      >
                        <Trash2 aria-hidden="true" />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="knowledge-state">
                {query ? "No matching entries." : "No entries this month."}
              </p>
            )}
          </section>

          <section className="finance-panel">
            <header>
              <h2>Budgets</h2>
              <span>{budgets.length}</span>
            </header>
            {budgets.length ? (
              <ul className="finance-list">
                {budgets.map((budget) => {
                  const spent = entries
                    .filter(
                      (e) =>
                        e.kind === "expense" &&
                        e.category.toLowerCase() ===
                          budget.category.toLowerCase(),
                    )
                    .reduce((s, e) => s + e.amount, 0);
                  const percent = budget.monthly_limit
                    ? Math.min(100, (spent / budget.monthly_limit) * 100)
                    : 0;
                  return (
                    <li key={budget.id} className="finance-budget">
                      <div>
                        <b>{budget.category}</b>
                        <small>
                          {money(spent)} of {money(budget.monthly_limit)}
                        </small>
                        <div className="finance-bar">
                          <i
                            style={{ width: `${percent}%` }}
                            data-over={
                              spent > budget.monthly_limit ? "true" : undefined
                            }
                          />
                        </div>
                      </div>
                      {confirming === `budget:${budget.id}` ? (
                        <>
                          <button
                            type="button"
                            className="danger"
                            disabled={busy}
                            onClick={() =>
                              void remove(
                                `/api/finance/budgets/${budget.id}`,
                                `budget:${budget.id}`,
                              )
                            }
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
                          aria-label={`Delete ${budget.category} budget`}
                          onClick={() => setConfirming(`budget:${budget.id}`)}
                        >
                          <Trash2 aria-hidden="true" />
                        </button>
                      )}
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="knowledge-state">No budgets yet.</p>
            )}
          </section>

          <section className="finance-panel">
            <header>
              <h2>Savings goals</h2>
              <span>{goals.length}</span>
            </header>
            {goals.length ? (
              <ul className="finance-list">
                {goals.map((goal) => {
                  const percent = goal.target_amount
                    ? Math.min(
                        100,
                        (goal.saved_amount / goal.target_amount) * 100,
                      )
                    : 0;
                  return (
                    <li key={goal.id} className="finance-budget">
                      <div>
                        <b>{goal.name}</b>
                        <small>
                          {money(goal.saved_amount)} of{" "}
                          {money(goal.target_amount)}
                          {goal.target_date ? ` · ${goal.target_date}` : ""}
                        </small>
                        <div className="finance-bar">
                          <i style={{ width: `${percent}%` }} />
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setGoalOpen({ goal })}
                      >
                        Edit
                      </button>
                      {confirming === `goal:${goal.id}` ? (
                        <>
                          <button
                            type="button"
                            className="danger"
                            disabled={busy}
                            onClick={() =>
                              void remove(
                                `/api/finance/goals/${goal.id}`,
                                `goal:${goal.id}`,
                              )
                            }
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
                          aria-label={`Delete ${goal.name}`}
                          onClick={() => setConfirming(`goal:${goal.id}`)}
                        >
                          <Trash2 aria-hidden="true" />
                        </button>
                      )}
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="knowledge-state">No savings goals yet.</p>
            )}
          </section>
        </div>
      )}

      <button
        type="button"
        className="finance-reload"
        onClick={() => void reload()}
      >
        <Wallet aria-hidden="true" /> Refresh
      </button>
      {actionError ? <p role="alert">{actionError}</p> : null}
      {entryOpen ? (
        <EntryDialog onClose={() => setEntryOpen(false)} onSaved={reload} />
      ) : null}
      {budgetOpen ? (
        <BudgetDialog onClose={() => setBudgetOpen(false)} onSaved={reload} />
      ) : null}
      {goalOpen ? (
        <GoalDialog
          goal={goalOpen.goal}
          onClose={() => setGoalOpen(null)}
          onSaved={reload}
        />
      ) : null}
    </section>
  );
}
