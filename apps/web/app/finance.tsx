"use client";
import { Landmark, Plus, Search, Trash2, Upload, Wallet } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type {
  Account,
  EntryKind,
  FinanceData,
  FinanceOverview,
  Goal,
  Transaction,
} from "./finance-types";
import { BudgetArt, GoalArt, LedgerArt } from "./illustrations";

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

type ImportRow = {
  provider_id: string;
  kind: "purchase" | "refund" | "income" | "saving" | "fee" | "transfer";
  status: "pending" | "booked";
  value_on: string;
  booked_on: string | null;
  amount_minor: number;
  currency: string;
  gbp_minor: number;
  merchant: string;
  reference: string;
  category: string;
};

function currentMonth() {
  try {
    const value = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Europe/London",
      year: "numeric",
      month: "2-digit",
    }).format(new Date());
    if (/^\d{4}-\d{2}$/.test(value)) return value;
  } catch {}
  return new Date().toISOString().slice(0, 7);
}

function minorMoney(value: number) {
  return money(value / 100);
}

function csvCells(line: string) {
  const cells: string[] = [];
  let value = "";
  let quoted = false;
  for (let index = 0; index < line.length; index += 1) {
    const character = line[index];
    if (character === '"') {
      if (quoted && line[index + 1] === '"') {
        value += '"';
        index += 1;
      } else {
        quoted = !quoted;
      }
    } else if (character === "," && !quoted) {
      cells.push(value.trim());
      value = "";
    } else {
      value += character;
    }
  }
  cells.push(value.trim());
  return cells;
}

function parseStatementCsv(text: string): {
  rows: ImportRow[];
  error: string;
} {
  const lines = text.split(/\r?\n/).filter((line) => line.trim());
  if (lines.length < 2)
    return {
      rows: [],
      error: "Add a header row and at least one transaction.",
    };
  const headers = csvCells(lines[0]).map((header) =>
    header.toLowerCase().replace(/\s+/g, "_"),
  );
  const dateKey = headers.includes("date") ? "date" : "value_on";
  if (!headers.includes(dateKey) || !headers.includes("amount"))
    return { rows: [], error: "The CSV needs date and amount columns." };
  const rows: ImportRow[] = [];
  for (let index = 1; index < lines.length; index += 1) {
    if (rows.length >= 1000) break;
    const cells = csvCells(lines[index]);
    const record = Object.fromEntries(
      headers.map((header, position) => [header, cells[position] ?? ""]),
    );
    const rawAmount = Number(
      String(record.amount ?? "").replace(/[£$,\s]/g, ""),
    );
    const valueOn = String(record[dateKey] ?? "").slice(0, 10);
    if (
      !Number.isFinite(rawAmount) ||
      rawAmount === 0 ||
      !/^\d{4}-\d{2}-\d{2}$/.test(valueOn)
    )
      return {
        rows: [],
        error: `Row ${index} needs a date (YYYY-MM-DD) and a non-zero amount.`,
      };
    const kind = String(
      record.kind || (rawAmount < 0 ? "purchase" : "income"),
    ) as ImportRow["kind"];
    if (
      !["purchase", "refund", "income", "saving", "fee", "transfer"].includes(
        kind,
      )
    )
      return { rows: [], error: `Row ${index} has an unsupported kind.` };
    const amountMinor = Math.round(Math.abs(rawAmount) * 100);
    const gbpMinor = record.gbp_amount
      ? Math.round(
          Math.abs(Number(String(record.gbp_amount).replace(/[£$,\s]/g, ""))) *
            100,
        )
      : amountMinor;
    const merchant = String(
      record.merchant || record.description || "Statement import",
    ).slice(0, 200);
    const slug = merchant
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .slice(0, 40);
    rows.push({
      provider_id: String(
        record.provider_id || `csv-${valueOn}-${index}-${amountMinor}-${slug}`,
      ).slice(0, 200),
      kind,
      status: record.status === "pending" ? "pending" : "booked",
      value_on: valueOn,
      booked_on: record.status === "pending" ? null : valueOn,
      amount_minor: amountMinor,
      currency: String(record.currency || "GBP")
        .toUpperCase()
        .slice(0, 3),
      gbp_minor: gbpMinor,
      merchant,
      reference: String(record.reference || "").slice(0, 200),
      category: String(record.category || "").slice(0, 60),
    });
  }
  if (!rows.length) return { rows: [], error: "No valid transactions found." };
  return { rows, error: "" };
}

function useFinanceOverview(month: string, nonce: number) {
  const [overview, setOverview] = useState<FinanceOverview | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    setError("");
    setOverview(null);
    fetch(
      `/api/finance/overview?month=${encodeURIComponent(month)}&refresh=${nonce}`,
      {
        cache: "no-store",
      },
    )
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const result = (await response.json()) as FinanceOverview;
        if (alive) setOverview(result);
      })
      .catch(() => {
        if (alive) setError("The selected month could not be calculated.");
      });
    return () => {
      alive = false;
    };
  }, [month, nonce]);
  return { overview, error };
}

function useFinanceLedger(month: string, nonce: number) {
  const [rows, setRows] = useState<Transaction[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    setError("");
    setRows(null);
    setTotal(0);
    fetch(
      `/api/finance/transactions?month=${encodeURIComponent(month)}&limit=200&refresh=${nonce}`,
      {
        cache: "no-store",
      },
    )
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const result = (await response.json()) as {
          rows: Transaction[];
          total: number;
        };
        if (!alive) return;
        setRows(result.rows);
        setTotal(result.total);
      })
      .catch(() => {
        if (alive) setError("Transactions could not be loaded.");
      });
    return () => {
      alive = false;
    };
  }, [month, nonce]);
  return { rows, total, error };
}

function AccountDialog({
  onClose,
  onSaved,
}: {
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [nickname, setNickname] = useState("Revolut");
  const [bankName, setBankName] = useState("Revolut");
  const [masked, setMasked] = useState("");
  const [kind, setKind] = useState<Account["kind"]>("current");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/finance/accounts", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
        body: JSON.stringify({
          bank_name: bankName,
          nickname,
          masked_id: masked,
          currency: "GBP",
          kind,
        }),
      });
      if (!response.ok) {
        setError("Account was not saved.");
        return;
      }
      await onSaved();
      onClose();
    } catch {
      setError("Account was not saved.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog open className="finance-dialog" aria-label="New finance account">
      <form onSubmit={save}>
        <div className="dialog-head">
          <b>New account</b>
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
            Name
            <input
              value={nickname}
              maxLength={80}
              required
              onChange={(event) => setNickname(event.target.value)}
            />
          </label>
          <label>
            Bank
            <input
              value={bankName}
              maxLength={80}
              onChange={(event) => setBankName(event.target.value)}
            />
          </label>
        </div>
        <div className="finance-form-row">
          <label>
            Masked account
            <input
              value={masked}
              maxLength={80}
              placeholder="•••• 4242"
              onChange={(event) => setMasked(event.target.value)}
            />
          </label>
          <label>
            Type
            <select
              value={kind}
              onChange={(event) =>
                setKind(event.target.value as Account["kind"])
              }
            >
              <option value="current">Current</option>
              <option value="savings">Savings</option>
              <option value="credit">Credit</option>
            </select>
          </label>
        </div>
        {error ? <p role="alert">{error}</p> : null}
        <div className="finance-form-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : "Add account"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

function ImportDialog({
  accounts,
  onClose,
  onImported,
}: {
  accounts: Account[];
  onClose: () => void;
  onImported: () => Promise<void>;
}) {
  const [accountId, setAccountId] = useState(accounts[0]?.id ?? "");
  const [text, setText] = useState("");
  const [rows, setRows] = useState<ImportRow[]>([]);
  const [fileName, setFileName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  function preview() {
    const result = parseStatementCsv(text);
    setRows(result.rows);
    setError(result.error);
  }
  async function importNow() {
    if (!rows.length || !accountId) return;
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/finance/transactions/import", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
        body: JSON.stringify({ account_id: accountId, source: "csv", rows }),
      });
      if (!response.ok) {
        setError("The statement was not imported.");
        return;
      }
      await onImported();
      onClose();
    } catch {
      setError("The statement was not imported.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      open
      className="finance-dialog wide"
      aria-label="Import a statement"
    >
      <div className="dialog-head">
        <b>Import a statement</b>
        <button
          type="button"
          className="icon-btn"
          aria-label="Close"
          onClick={onClose}
        >
          ×
        </button>
      </div>
      {!accounts.length ? (
        <div className="empty-panel">
          <Landmark aria-hidden="true" />
          <div>
            <b>Add an account first</b>
            <p>Close this and create the account the statement belongs to.</p>
          </div>
        </div>
      ) : (
        <>
          <label>
            Account
            <select
              value={accountId}
              onChange={(event) => setAccountId(event.target.value)}
            >
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.nickname || account.bank_name || "Account"}
                </option>
              ))}
            </select>
          </label>
          <label>
            CSV file
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={async (event) => {
                const file = event.target.files?.[0];
                if (!file) return;
                setFileName(file.name);
                setText(await file.text());
                setRows([]);
                setError("");
              }}
            />
          </label>
          <label>
            Or paste the statement
            <textarea
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="date,description,amount,currency,kind,status,category"
            />
          </label>
          <div className="import-actions">
            <button type="button" onClick={preview} disabled={!text.trim()}>
              Preview
            </button>
            <button
              type="button"
              className="primary"
              onClick={() => void importNow()}
              disabled={busy || !rows.length}
            >
              {busy ? "Importing…" : `Import ${rows.length || ""}`}
            </button>
          </div>
          {error ? <p role="alert">{error}</p> : null}
          {rows.length ? (
            <div className="import-preview">
              <p>
                {fileName || "Statement"} · {rows.length} rows ready
              </p>
              <ul>
                {rows.slice(0, 3).map((row) => (
                  <li key={row.provider_id}>
                    <span>{row.value_on}</span>
                    <b>{row.merchant}</b>
                    <span>{money(row.gbp_minor / 100)}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      )}
    </dialog>
  );
}

const CATEGORIES = [
  "housing",
  "bills",
  "groceries",
  "commuting",
  "dining",
  "subscriptions",
  "leisure",
  "travel",
  "health",
  "shopping",
  "family support",
  "miscellaneous",
];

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
  const [month, setMonth] = useState(currentMonth);
  const [query, setQuery] = useState("");
  const [entryOpen, setEntryOpen] = useState(false);
  const [budgetOpen, setBudgetOpen] = useState(false);
  const [goalOpen, setGoalOpen] = useState<{ goal?: Goal } | null>(null);
  const [accountOpen, setAccountOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const [nonce, setNonce] = useState(0);

  const { overview: fetchedOverview, error: overviewError } =
    useFinanceOverview(month, nonce);
  const {
    rows: ledgerRows,
    total,
    error: ledgerError,
  } = useFinanceLedger(month, nonce);

  const overview =
    fetchedOverview ?? (data?.overview.month === month ? data.overview : null);
  const accounts = data?.accounts ?? [];
  const goals = data?.goals ?? [];
  const transactions =
    ledgerRows ?? (data?.overview.month === month ? data.transactions : []);
  const budgets = [...(overview?.budgets ?? [])].sort(
    (a, b) =>
      a.remaining_minor - b.remaining_minor ||
      a.category.localeCompare(b.category),
  );
  const totals = overview?.totals;
  const term = query.trim().toLowerCase();
  const matches = term
    ? transactions.filter((transaction) =>
        [
          transaction.merchant,
          transaction.category,
          transaction.note,
          transaction.reference,
          transaction.account_name,
          transaction.kind,
          transaction.status,
        ]
          .join(" ")
          .toLowerCase()
          .includes(term),
      )
    : transactions;
  const uncategorised = transactions.filter(
    (transaction) =>
      transaction.source === "bank" &&
      !transaction.category &&
      !transaction.excluded,
  ).length;

  async function refresh() {
    await reload();
    setNonce((value) => value + 1);
  }

  async function remove(path: string, key: string) {
    setBusy(true);
    setActionError("");
    try {
      const response = await fetch(path, {
        method: "DELETE",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
      });
      if (!response.ok) throw new Error();
      await refresh();
      setConfirming(null);
    } catch {
      setActionError("That item was not deleted.");
    } finally {
      setBusy(false);
    }
  }

  async function categorise(id: string, category: string) {
    setBusy(true);
    setActionError("");
    try {
      const response = await fetch(
        `/api/finance/transactions/${id}/annotations`,
        {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
            "X-HQ-Request": "1",
          },
          body: JSON.stringify({ category }),
        },
      );
      if (!response.ok) throw new Error();
      await refresh();
    } catch {
      setActionError("That category was not saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="finance-page">
      <div className="page-head finance-head">
        <div>
          <p className="eyebrow">Money · GBP</p>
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
          <button
            type="button"
            className="secondary"
            onClick={() => setBudgetOpen(true)}
          >
            Add budget
          </button>
          <button
            type="button"
            className="secondary"
            onClick={() => setGoalOpen({})}
          >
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
            onChange={(event) => setMonth(event.target.value)}
          />
        </label>
        <div>
          <small>Income</small>
          <b>{totals?.income ?? money(0)}</b>
        </div>
        <div>
          <small>Net spend</small>
          <b>{totals?.spend ?? money(0)}</b>
        </div>
        <div>
          <small>Saved</small>
          <b>{totals?.savings ?? money(0)}</b>
        </div>
        <div>
          <small>Pending</small>
          <b>{totals?.pending ?? money(0)}</b>
        </div>
        <div>
          <small>After pending</small>
          <b>{totals?.after_pending ?? money(0)}</b>
        </div>
      </div>

      <div className="finance-meta">
        <span>
          <b>£{totals?.budget_limit ?? "0.00"}</b> budget
        </span>
        <span>
          <b>£{totals?.cash_surplus ?? "0.00"}</b> cash surplus
        </span>
        <span>
          <b>£{totals?.unbudgeted ?? "0.00"}</b> unbudgeted
        </span>
        <span>
          {overview?.connected
            ? overview.stale
              ? "Bank data is stale"
              : "Bank data is current"
            : "Manual entries only"}
        </span>
      </div>

      <div className="finance-toolbar">
        <div className="notes-search">
          <Search aria-hidden="true" />
          <input
            aria-label="Search transactions"
            placeholder="Search merchant, category or reference…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
        <span className="notes-count">
          {term ? `${matches.length} of ${total}` : `${total} transactions`}
        </span>
      </div>

      {overviewError || ledgerError ? (
        <p className="finance-note" role="alert">
          {overviewError || ledgerError}
        </p>
      ) : null}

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
              <h2>Budgets</h2>
              <span>{budgets.length}</span>
            </header>
            {budgets.length ? (
              <ul className="finance-list">
                {budgets.map((budget) => (
                  <li key={budget.id} className="finance-budget">
                    <div>
                      <b>{budget.category}</b>
                      <small>
                        {budget.booked} of {budget.effective_limit} ·{" "}
                        {budget.remaining} left
                        {budget.carry_minor ? ` · ${budget.carry} carry` : ""}
                      </small>
                      <div className="finance-bar">
                        <i
                          style={{
                            width: `${Math.min(100, Math.max(0, budget.percent ?? 0))}%`,
                          }}
                          data-over={
                            budget.remaining_minor < 0 ? "true" : undefined
                          }
                        />
                      </div>
                      {budget.pending_minor ? (
                        <em className="finance-pending-line">
                          {budget.pending} pending · {budget.after_pending}{" "}
                          after pending
                        </em>
                      ) : null}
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
                ))}
              </ul>
            ) : (
              <div className="empty-panel">
                <BudgetArt />
                <div>
                  <b>No budgets yet</b>
                  <p>
                    Set a monthly limit for the categories you want to watch.
                  </p>
                </div>
                <button
                  type="button"
                  className="ov-text-action"
                  onClick={() => setBudgetOpen(true)}
                >
                  <Plus aria-hidden="true" /> Add budget
                </button>
              </div>
            )}
          </section>

          <section className="finance-panel">
            <header>
              <h2>Accounts</h2>
              <span>{accounts.length}</span>
            </header>
            <div className="finance-account-actions">
              <button
                type="button"
                className="secondary"
                onClick={() => setAccountOpen(true)}
              >
                <Landmark aria-hidden="true" /> Add account
              </button>
              <button
                type="button"
                className="secondary"
                disabled={!accounts.length}
                onClick={() => setImportOpen(true)}
              >
                <Upload aria-hidden="true" /> Import CSV
              </button>
            </div>
            {accounts.length ? (
              <ul className="finance-list finance-accounts">
                {accounts.map((account) => (
                  <li key={account.id} className="finance-account">
                    <Landmark aria-hidden="true" />
                    <div>
                      <b>{account.nickname || account.bank_name}</b>
                      <small>
                        {[account.bank_name, account.masked_id, account.kind]
                          .filter(Boolean)
                          .join(" · ")}
                      </small>
                    </div>
                    <span>{account.currency}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="empty-panel">
                <Landmark className="empty-icon" aria-hidden="true" />
                <div>
                  <b>No accounts yet</b>
                  <p>
                    Add a manual account, or import a statement once the account
                    exists.
                  </p>
                </div>
              </div>
            )}
            <p className="finance-note">
              Live bank sync is not connected in this build. Manual entries and
              CSV statements work now; Enable Banking is the next adapter.
            </p>
          </section>

          <section className="finance-panel wide">
            <header>
              <h2>Transactions</h2>
              <span>{matches.length}</span>
            </header>
            {matches.length ? (
              <ul className="finance-list finance-transactions">
                {matches.map((transaction) => {
                  const debit =
                    transaction.kind === "purchase" ||
                    transaction.kind === "fee";
                  return (
                    <li key={transaction.id} className="finance-transaction">
                      <span
                        className={`finance-tx-mark ${transaction.status}`}
                        aria-hidden="true"
                      />
                      <div>
                        <b>{transaction.merchant}</b>
                        <small>
                          {transaction.category || "Uncategorised"} ·{" "}
                          {transaction.date} · {transaction.account_name}
                          {transaction.status === "pending" ? " · pending" : ""}
                        </small>
                      </div>
                      {transaction.source === "bank" &&
                      !transaction.category ? (
                        <select
                          className="finance-category-select"
                          aria-label={`Categorise ${transaction.merchant}`}
                          defaultValue=""
                          disabled={busy}
                          onChange={(event) => {
                            if (event.target.value)
                              void categorise(
                                transaction.id,
                                event.target.value,
                              );
                          }}
                        >
                          <option value="">Categorise…</option>
                          {CATEGORIES.map((category) => (
                            <option key={category} value={category}>
                              {category}
                            </option>
                          ))}
                        </select>
                      ) : null}
                      <span
                        className={`finance-amount ${debit ? "debit" : "credit"}`}
                      >
                        {debit ? "−" : "+"}
                        {money(transaction.gbp_minor / 100)}
                      </span>
                    </li>
                  );
                })}
              </ul>
            ) : query ? (
              <p className="knowledge-state">No matching transactions.</p>
            ) : (
              <div className="empty-panel">
                <LedgerArt />
                <div>
                  <b>No transactions this month</b>
                  <p>
                    Add a manual entry or import a CSV statement to start the
                    ledger.
                  </p>
                </div>
                <button
                  type="button"
                  className="ov-text-action"
                  onClick={() => setEntryOpen(true)}
                >
                  <Plus aria-hidden="true" /> Add entry
                </button>
              </div>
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
              <div className="empty-panel">
                <GoalArt />
                <div>
                  <b>No savings goals yet</b>
                  <p>
                    Name the thing you are saving for and the date that matters.
                  </p>
                </div>
                <button
                  type="button"
                  className="ov-text-action"
                  onClick={() => setGoalOpen({})}
                >
                  <Plus aria-hidden="true" /> Add goal
                </button>
              </div>
            )}
          </section>

          <section className="finance-panel">
            <header>
              <h2>Review</h2>
              <span>{uncategorised}</span>
            </header>
            <div className="finance-review">
              <div>
                <b>{uncategorised}</b>
                <small>uncategorised bank items</small>
              </div>
              <div>
                <b>{overview?.unbudgeted.length ?? 0}</b>
                <small>unbudgeted categories</small>
              </div>
              <div>
                <b>
                  {overview?.connected
                    ? overview.stale
                      ? "Stale"
                      : "Current"
                    : "Manual"}
                </b>
                <small>
                  {overview?.last_sync_at
                    ? `Last sync ${overview.last_sync_at.slice(0, 10)}`
                    : "No bank sync yet"}
                </small>
              </div>
            </div>
            {overview?.unbudgeted.length ? (
              <ul className="finance-list finance-unbudgeted">
                {overview.unbudgeted.slice(0, 4).map((row) => (
                  <li key={row.category}>
                    <div>
                      <b>{row.category}</b>
                      <small>
                        {row.booked} booked
                        {row.pending_minor ? ` · ${row.pending} pending` : ""}
                      </small>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="finance-note">
                No unbudgeted spending. Review is clear.
              </p>
            )}
          </section>
        </div>
      )}

      <button
        type="button"
        className="finance-reload"
        onClick={() => void refresh()}
      >
        <Wallet aria-hidden="true" /> Refresh
      </button>
      {actionError ? <p role="alert">{actionError}</p> : null}
      {entryOpen ? (
        <EntryDialog onClose={() => setEntryOpen(false)} onSaved={refresh} />
      ) : null}
      {budgetOpen ? (
        <BudgetDialog onClose={() => setBudgetOpen(false)} onSaved={refresh} />
      ) : null}
      {goalOpen ? (
        <GoalDialog
          goal={goalOpen.goal}
          onClose={() => setGoalOpen(null)}
          onSaved={refresh}
        />
      ) : null}
      {accountOpen ? (
        <AccountDialog
          onClose={() => setAccountOpen(false)}
          onSaved={refresh}
        />
      ) : null}
      {importOpen ? (
        <ImportDialog
          accounts={accounts}
          onClose={() => setImportOpen(false)}
          onImported={refresh}
        />
      ) : null}
    </section>
  );
}
