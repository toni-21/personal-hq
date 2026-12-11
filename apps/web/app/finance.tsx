"use client";
import {
  ChevronDown,
  ChevronsUpDown,
  ChevronUp,
  Landmark,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type {
  Account,
  Connection,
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

// Keep the selected month while navigating inside the SPA. A full reload
// re-evaluates this module and starts again on the current month.
let rememberedMonth: string | null = null;

function minorMoney(value: number) {
  return money(value / 100);
}

function transactionTotals(rows: Transaction[]) {
  let income = 0;
  let spend = 0;
  let savings = 0;
  let pending = 0;
  for (const row of rows) {
    if (row.kind === "income") income += row.gbp_minor;
    else if (row.kind === "saving") savings += row.gbp_minor;
    else if (row.kind === "purchase" || row.kind === "fee") {
      if (row.status === "pending") pending += row.gbp_minor;
      else spend += row.gbp_minor;
    } else if (row.kind === "refund" && row.status === "booked") {
      spend -= row.gbp_minor;
    }
  }
  return { income, spend, savings, pending, cash: income - spend };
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

type HeaderMapping = Partial<Record<string, string | null>>;

function normalizedHeader(value: string) {
  return value.trim().toLowerCase().replace(/\s+/g, "_");
}

function csvHeaderNames(text: string) {
  const first = text.split(/\r?\n/).find((line) => line.trim());
  return first ? csvCells(first) : [];
}

function isoDate(value: string) {
  const raw = value.trim().slice(0, 10);
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw;
  const short = raw.match(/^(\d{1,2})[/.](\d{1,2})[/.](\d{4})$/);
  if (short) {
    return `${short[3]}-${short[2].padStart(2, "0")}-${short[1].padStart(2, "0")}`;
  }
  const tiny = raw.match(/^(\d{1,2})[/.](\d{1,2})[/.](\d{2})$/);
  if (tiny) {
    return `20${tiny[3]}-${tiny[2].padStart(2, "0")}-${tiny[1].padStart(2, "0")}`;
  }
  return "";
}

function parseStatementCsv(
  text: string,
  mapping: HeaderMapping = {},
): {
  rows: ImportRow[];
  error: string;
} {
  const lines = text.split(/\r?\n/).filter((line) => line.trim());
  if (lines.length < 2)
    return {
      rows: [],
      error: "Add a header row and at least one transaction.",
    };
  const rawHeaders = csvCells(lines[0]);
  const headers = rawHeaders.map(normalizedHeader);
  const find = (key: string, aliases: string[]) => {
    const mapped = mapping[key];
    if (mapped) {
      const index = headers.indexOf(normalizedHeader(mapped));
      if (index >= 0) return index;
    }
    for (const alias of aliases) {
      const index = headers.indexOf(alias);
      if (index >= 0) return index;
    }
    return -1;
  };
  const dateIndex = find("date", [
    "date",
    "value_on",
    "transaction_date",
    "posted_date",
    "completed_date",
    "date_completed",
    "started_date",
  ]);
  const amountIndex = find("amount", ["amount", "value", "transaction_amount"]);
  const debitIndex = find("debit", [
    "debit",
    "debit_amount",
    "money_out",
    "paid_out",
  ]);
  const creditIndex = find("credit", [
    "credit",
    "credit_amount",
    "money_in",
    "paid_in",
  ]);
  if (dateIndex < 0 || (amountIndex < 0 && debitIndex < 0 && creditIndex < 0))
    return {
      rows: [],
      error:
        "The CSV needs a date and an amount, debit or credit column. Use AI mapping if the headers are unfamiliar.",
    };
  const descriptionIndex = find("description", [
    "description",
    "merchant",
    "payee",
    "details",
    "narrative",
    "memo",
  ]);
  const providerIndex = find("provider_id", [
    "provider_id",
    "transaction_id",
    "id",
    "reference_id",
  ]);
  const referenceIndex = find("reference", ["reference", "ref", "notes"]);
  const currencyIndex = find("currency", ["currency", "ccy"]);
  const kindIndex = find("kind", ["kind", "transaction_type", "type"]);
  const statusIndex = find("status", ["status", "state", "cleared"]);
  const categoryIndex = find("category", ["category", "group"]);
  const gbpIndex = find("gbp_amount", [
    "gbp_amount",
    "gbp",
    "amount_gbp",
    "settled_amount",
  ]);
  const rows: ImportRow[] = [];
  for (let index = 1; index < lines.length; index += 1) {
    if (rows.length >= 1000) break;
    const cells = csvCells(lines[index]);
    const cell = (position: number) =>
      position >= 0 ? String(cells[position] ?? "") : "";
    const dateValue = isoDate(cell(dateIndex));
    let rawAmount = Number(cell(amountIndex).replace(/[£$€,\s]/g, ""));
    if (!Number.isFinite(rawAmount) || rawAmount === 0) {
      const debit = Number(cell(debitIndex).replace(/[£$€,\s]/g, ""));
      const credit = Number(cell(creditIndex).replace(/[£$€,\s]/g, ""));
      if (Number.isFinite(debit) && debit !== 0) rawAmount = -debit;
      else if (Number.isFinite(credit) && credit !== 0) rawAmount = credit;
    }
    if (
      !Number.isFinite(rawAmount) ||
      rawAmount === 0 ||
      !/^\d{4}-\d{2}-\d{2}$/.test(dateValue)
    )
      return {
        rows: [],
        error: `Row ${index} needs a date (YYYY-MM-DD or DD/MM/YYYY) and a non-zero amount.`,
      };
    const rawKind = String(cell(kindIndex)).toLowerCase();
    const kind = (
      rawKind.includes("refund") || rawKind.includes("reversal")
        ? "refund"
        : rawKind.includes("fee") || rawKind.includes("charge")
          ? "fee"
          : rawKind.includes("saving")
            ? "saving"
            : rawKind.includes("card") ||
                rawKind.includes("payment") ||
                rawKind.includes("debit") ||
                rawKind.includes("purchase") ||
                rawKind.includes("direct debit") ||
                rawKind.includes("standing order")
              ? rawAmount < 0
                ? "purchase"
                : "income"
              : rawKind.includes("topup") ||
                  rawKind.includes("top up") ||
                  rawKind.includes("transfer") ||
                  rawKind.includes("credit") ||
                  rawKind.includes("salary") ||
                  rawKind.includes("interest")
                ? rawAmount < 0
                  ? "purchase"
                  : "income"
                : rawAmount < 0
                  ? "purchase"
                  : "income"
    ) as ImportRow["kind"];
    const amountMinor = Math.round(Math.abs(rawAmount) * 100);
    const gbpValue = Number(cell(gbpIndex).replace(/[£$€,\s]/g, ""));
    const gbpMinor =
      Number.isFinite(gbpValue) && gbpValue !== 0
        ? Math.round(Math.abs(gbpValue) * 100)
        : amountMinor;
    const merchant = String(cell(descriptionIndex) || "Statement import").slice(
      0,
      200,
    );
    const slug = merchant
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .slice(0, 40);
    const rawStatus = cell(statusIndex).toLowerCase();
    const status =
      rawStatus.includes("pending") || rawStatus.includes("authoris")
        ? "pending"
        : "booked";
    rows.push({
      provider_id: String(
        cell(providerIndex) ||
          `csv-${dateValue}-${index}-${amountMinor}-${slug}`,
      ).slice(0, 200),
      kind,
      status,
      value_on: dateValue,
      booked_on: status === "pending" ? null : dateValue,
      amount_minor: amountMinor,
      currency: (cell(currencyIndex) || "GBP").toUpperCase().slice(0, 3),
      gbp_minor: gbpMinor,
      merchant,
      reference: cell(referenceIndex).slice(0, 200),
      category: cell(categoryIndex).slice(0, 60),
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

function formatSortCode(value: string) {
  const digits = value.replace(/\D/g, "").slice(0, 6);
  return digits.replace(/(\d{2})(?=\d)/g, "$1-");
}

const MONTH_LABELS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

function shortDate(value: string) {
  const [year, month, day] = value.split("-");
  const label = MONTH_LABELS[Number(month) - 1];
  if (!year || !label || !day) return value;
  return `${day} ${label}`;
}

type SortKey =
  | "date"
  | "merchant"
  | "account"
  | "category"
  | "status"
  | "amount";

function isDebit(transaction: Transaction) {
  return transaction.kind === "purchase" || transaction.kind === "fee";
}

function signedAmount(transaction: Transaction) {
  return isDebit(transaction) ? -transaction.gbp_minor : transaction.gbp_minor;
}

function sortValue(transaction: Transaction, key: SortKey) {
  if (key === "amount") return signedAmount(transaction);
  if (key === "date") return transaction.date;
  if (key === "merchant") return transaction.merchant.toLowerCase();
  if (key === "account") return (transaction.account_name || "").toLowerCase();
  if (key === "category")
    return (transaction.category || "\uffff").toLowerCase();
  return transaction.status;
}

function AccountDialog({
  account,
  onClose,
  onSaved,
}: {
  account?: Account;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [nickname, setNickname] = useState(account?.nickname ?? "");
  const [bankName, setBankName] = useState(account?.bank_name ?? "");
  const [holderName, setHolderName] = useState(account?.holder_name ?? "");
  const [sortCode, setSortCode] = useState(
    formatSortCode(account?.sort_code ?? ""),
  );
  const [accountNumber, setAccountNumber] = useState("");
  const [ibanLast4, setIbanLast4] = useState(account?.iban_last4 ?? "");
  const [currency, setCurrency] = useState(account?.currency ?? "GBP");
  const [kind, setKind] = useState<Account["kind"]>(account?.kind ?? "current");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload: Record<string, unknown> = {
        bank_name: bankName,
        nickname,
        holder_name: holderName,
        sort_code: sortCode,
        currency,
        kind,
      };
      if (accountNumber.trim()) payload.account_number = accountNumber;
      if (ibanLast4.trim()) payload.iban_last4 = ibanLast4;
      const response = await fetch(
        account
          ? `/api/finance/accounts/${account.id}`
          : "/api/finance/accounts",
        {
          method: account ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
          body: JSON.stringify(payload),
        },
      );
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
    <dialog
      open
      className="finance-dialog wide"
      aria-label={account ? "Edit finance account" : "New finance account"}
    >
      <form onSubmit={save}>
        <div className="dialog-head">
          <b>{account ? "Edit account" : "New account"}</b>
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
            Account name
            <input
              value={nickname}
              maxLength={80}
              required
              placeholder="Revolut current"
              onChange={(event) => setNickname(event.target.value)}
            />
          </label>
          <label>
            Bank
            <input
              value={bankName}
              list="hq-banks"
              maxLength={80}
              placeholder="Revolut, Lloyds, Monzo…"
              onChange={(event) => setBankName(event.target.value)}
            />
            <datalist id="hq-banks">
              {[
                "Revolut",
                "Lloyds",
                "Monzo",
                "Starling",
                "HSBC",
                "Barclays",
                "NatWest",
                "Santander",
                "Nationwide",
                "Halifax",
                "TSB",
                "Co-operative Bank",
                "First Direct",
                "Metro Bank",
                "Other",
              ].map((bank) => (
                <option key={bank} value={bank} />
              ))}
            </datalist>
          </label>
        </div>
        <label>
          Account holder
          <input
            value={holderName}
            maxLength={120}
            placeholder="Name as it appears at the bank"
            onChange={(event) => setHolderName(event.target.value)}
          />
        </label>
        <div className="finance-form-row">
          <label>
            Sort code
            <input
              value={sortCode}
              inputMode="numeric"
              maxLength={8}
              placeholder="00-00-00"
              onChange={(event) =>
                setSortCode(formatSortCode(event.target.value))
              }
            />
          </label>
          <label>
            Account number
            <input
              value={accountNumber}
              inputMode="numeric"
              maxLength={8}
              placeholder={
                account?.account_last4
                  ? `•••• ${account.account_last4} (leave blank to keep)`
                  : "8 digits"
              }
              onChange={(event) =>
                setAccountNumber(event.target.value.replace(/\D/g, ""))
              }
            />
          </label>
        </div>
        <div className="finance-form-row">
          <label>
            Type
            <select
              value={kind}
              onChange={(event) =>
                setKind(event.target.value as Account["kind"])
              }
            >
              <option value="current">Current account</option>
              <option value="savings">Savings account</option>
              <option value="credit">Credit card</option>
            </select>
          </label>
          <label>
            Currency
            <select
              value={currency}
              onChange={(event) => setCurrency(event.target.value)}
            >
              <option value="GBP">GBP</option>
              <option value="EUR">EUR</option>
              <option value="USD">USD</option>
              <option value="NGN">NGN</option>
            </select>
          </label>
        </div>
        <label>
          IBAN last four <span className="finance-optional">(optional)</span>
          <input
            value={ibanLast4}
            maxLength={4}
            placeholder="1234"
            onChange={(event) =>
              setIbanLast4(event.target.value.replace(/\D/g, ""))
            }
          />
        </label>
        <p className="finance-note">
          Read-only details. Personal HQ never asks for online banking
          credentials, PINs or passwords. Only the last four account digits are
          stored.
        </p>
        {error ? <p role="alert">{error}</p> : null}
        <div className="finance-form-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : account ? "Save account" : "Add account"}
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
  const [mapping, setMapping] = useState<HeaderMapping>({});
  const [error, setError] = useState("");
  const [aiError, setAiError] = useState("");
  const [aiBusy, setAiBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  function preview() {
    const result = parseStatementCsv(text, mapping);
    setRows(result.rows);
    setError(result.error);
  }
  async function mapWithAi() {
    const headers = csvHeaderNames(text);
    if (!headers.length) {
      setAiError("Add a header row first.");
      return;
    }
    setAiBusy(true);
    setAiError("");
    try {
      const response = await fetch("/api/finance/transactions/import/analyze", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-HQ-Request": "1",
        },
        body: JSON.stringify({ headers }),
      });
      if (!response.ok) throw new Error();
      const result = (await response.json()) as HeaderMapping;
      setMapping(result);
      const parsed = parseStatementCsv(text, result);
      setRows(parsed.rows);
      setError(parsed.error);
    } catch {
      setAiError(
        "AI header mapping is unavailable. Rename the CSV headers or use Preview.",
      );
    } finally {
      setAiBusy(false);
    }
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
      <div className="import-body">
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
                  const content = await file.text();
                  const parsed = parseStatementCsv(content, {});
                  setFileName(file.name);
                  setText(content);
                  setMapping({});
                  setRows(parsed.rows);
                  setError(parsed.error);
                  setAiError("");
                }}
              />
            </label>
            <label>
              Or paste the statement
              <textarea
                value={text}
                onChange={(event) => {
                  setText(event.target.value);
                  setMapping({});
                  setRows([]);
                  setError("");
                  setAiError("");
                }}
                placeholder="date,description,amount,currency,kind,status,category"
              />
            </label>
            <div className="import-actions">
              <button
                type="button"
                className="secondary"
                onClick={preview}
                disabled={!text.trim()}
              >
                Preview
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => void mapWithAi()}
                disabled={aiBusy || !text.trim()}
              >
                {aiBusy ? "Mapping…" : "Map headers with AI"}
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
            <p className="finance-note">
              AI mapping sends column names only, never transaction rows.
              Account numbers, sort codes, card numbers, IBANs and addresses are
              ignored.
            </p>
            {aiError ? (
              <p className="finance-note" role="alert">
                {aiError}
              </p>
            ) : null}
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
      </div>
    </dialog>
  );
}

type BankMeta = {
  enabled: boolean;
  name: string;
  environment: string;
  countries: string[];
};

type Bank = {
  name: string;
  country: string;
  maximum_consent_validity: number | null;
};

const CONNECTION_STATUS: Record<string, string> = {
  pending: "Waiting for consent",
  active: "Connected",
  expired: "Consent expired",
  disconnected: "Disconnected",
  error: "Needs attention",
};

function regionName(code: string) {
  try {
    return new Intl.DisplayNames(["en"], { type: "region" }).of(code) ?? code;
  } catch {
    return code;
  }
}

function connectionStatusLabel(connection: Connection) {
  const status = CONNECTION_STATUS[connection.status] ?? connection.status;
  if (connection.status !== "active") return status;
  if (!connection.last_success_at) return `${status} · not synced yet`;
  const date = new Date(connection.last_success_at);
  if (Number.isNaN(date.getTime())) return status;
  return `${status} · synced ${date.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  })}`;
}

function BankConnectDialog({ onClose }: { onClose: () => void }) {
  const [meta, setMeta] = useState<BankMeta | null>(null);
  const [country, setCountry] = useState("");
  const [banks, setBanks] = useState<Bank[]>([]);
  const [bank, setBank] = useState("");
  const [banksLoading, setBanksLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    fetch("/api/finance/connections/meta", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        return (await response.json()) as BankMeta;
      })
      .then((result) => {
        if (!alive) return;
        setMeta(result);
        if (!result.enabled) {
          setError("Bank sync is not enabled in this build.");
          return;
        }
        const countries = result.countries ?? [];
        setCountry(
          countries.includes("GB")
            ? "GB"
            : countries.includes("FI")
              ? "FI"
              : (countries[0] ?? ""),
        );
      })
      .catch(() => {
        if (alive) setError("Enable Banking is unavailable.");
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!country) return;
    let alive = true;
    setBanksLoading(true);
    setError("");
    fetch(
      `/api/finance/connections/aspsps?country=${encodeURIComponent(country)}`,
      { cache: "no-store" },
    )
      .then(async (response) => {
        if (!response.ok) throw new Error();
        return (await response.json()) as Bank[];
      })
      .then((result) => {
        if (!alive) return;
        setBanks(result);
        setBank("");
      })
      .catch(() => {
        if (alive) {
          setBanks([]);
          setError("Banks could not be loaded for that country.");
        }
      })
      .finally(() => {
        if (alive) setBanksLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [country]);

  async function connect() {
    if (!bank || !country) return;
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/finance/connections/start", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
        body: JSON.stringify({ bank_name: bank, country }),
      });
      if (!response.ok) {
        const detail = (await response.json().catch(() => ({}))) as {
          detail?: string;
        };
        setError(detail.detail || "The bank link could not start.");
        return;
      }
      const result = (await response.json()) as { url?: string };
      if (!result.url) {
        setError("Enable Banking did not return a consent link.");
        return;
      }
      window.location.assign(result.url);
    } catch {
      setError("The bank link could not start.");
    } finally {
      setBusy(false);
    }
  }

  const sandbox = meta?.environment === "sandbox";

  return (
    <dialog open className="finance-dialog" aria-label="Connect a bank">
      <div className="import-body">
        <div className="dialog-head">
          <b>Connect a bank</b>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close"
            onClick={onClose}
          >
            ×
          </button>
        </div>
        <p className="finance-note">
          Read-only. Personal HQ never asks for your bank password, PIN or card
          details.
        </p>
        {meta ? (
          <>
            <label>
              Country
              <select
                value={country}
                onChange={(event) => setCountry(event.target.value)}
              >
                {meta.countries.map((code) => (
                  <option key={code} value={code}>
                    {regionName(code)} ({code})
                  </option>
                ))}
              </select>
            </label>
            <label>
              Bank
              <select
                value={bank}
                onChange={(event) => setBank(event.target.value)}
                disabled={banksLoading || !banks.length}
              >
                <option value="">
                  {banksLoading ? "Loading banks…" : "Choose a bank"}
                </option>
                {banks.map((option) => (
                  <option key={option.name} value={option.name}>
                    {option.name}
                  </option>
                ))}
              </select>
            </label>
            {sandbox ? (
              <p className="finance-note">
                Sandbox has no UK banks. Use Mock ASPSP or a bank in the listed
                country. Revolut UK needs a production application.
              </p>
            ) : null}
            {!banksLoading && !banks.length ? (
              <p className="finance-note">
                No banks are available for this country in this environment.
              </p>
            ) : null}
          </>
        ) : (
          <p className="finance-note">Checking Enable Banking…</p>
        )}
        {error ? <p role="alert">{error}</p> : null}
        <div className="import-actions">
          <button type="button" className="secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="primary"
            onClick={() => void connect()}
            disabled={busy || !bank}
          >
            {busy ? "Opening…" : "Continue to bank"}
          </button>
        </div>
      </div>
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
  const [month, setMonth] = useState(() => rememberedMonth ?? currentMonth());
  const [query, setQuery] = useState("");
  const [entryOpen, setEntryOpen] = useState(false);
  const [budgetOpen, setBudgetOpen] = useState(false);
  const [goalOpen, setGoalOpen] = useState<{ goal?: Goal } | null>(null);
  const [accountDialog, setAccountDialog] = useState<{
    account?: Account;
  } | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [bankOpen, setBankOpen] = useState(false);
  const [accountFilter, setAccountFilter] = useState("all");
  const [dateFilter, setDateFilter] = useState("all");
  const [merchantFilter, setMerchantFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [amountFilter, setAmountFilter] = useState("all");
  const [sort, setSort] = useState<{ key: SortKey; direction: "asc" | "desc" }>(
    {
      key: "date",
      direction: "desc",
    },
  );
  const [confirming, setConfirming] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (/^\d{4}-\d{2}$/.test(month)) rememberedMonth = month;
  }, [month]);

  const { overview: fetchedOverview, error: overviewError } =
    useFinanceOverview(month, nonce);
  const { rows: ledgerRows, error: ledgerError } = useFinanceLedger(
    month,
    nonce,
  );

  const overview =
    fetchedOverview ?? (data?.overview.month === month ? data.overview : null);
  const accounts = data?.accounts ?? [];
  const connections = data?.connections ?? [];
  const goals = data?.goals ?? [];
  const transactions =
    ledgerRows ?? (data?.overview.month === month ? data.transactions : []);
  const scopedTransactions =
    accountFilter === "all"
      ? transactions
      : transactions.filter(
          (transaction) => transaction.account_id === accountFilter,
        );
  const scoped = transactionTotals(scopedTransactions);
  const scopedView = accountFilter !== "all";
  const budgets = [...(overview?.budgets ?? [])].sort(
    (a, b) =>
      a.remaining_minor - b.remaining_minor ||
      a.category.localeCompare(b.category),
  );
  const totals = overview?.totals;
  const term = query.trim().toLowerCase();
  const matches = term
    ? scopedTransactions.filter((transaction) =>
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
    : scopedTransactions;
  const merchantNeedle = merchantFilter.trim().toLowerCase();
  const filteredTransactions = matches.filter((transaction) => {
    if (dateFilter !== "all" && transaction.date !== dateFilter) return false;
    if (
      merchantNeedle &&
      !transaction.merchant.toLowerCase().includes(merchantNeedle)
    )
      return false;
    if (categoryFilter === "uncategorised" && transaction.category)
      return false;
    if (
      categoryFilter !== "all" &&
      categoryFilter !== "uncategorised" &&
      transaction.category !== categoryFilter
    )
      return false;
    if (statusFilter !== "all" && transaction.status !== statusFilter)
      return false;
    if (amountFilter === "debit" && !isDebit(transaction)) return false;
    if (amountFilter === "credit" && isDebit(transaction)) return false;
    return true;
  });
  const sortedTransactions = [...filteredTransactions].sort((left, right) => {
    const leftValue = sortValue(left, sort.key);
    const rightValue = sortValue(right, sort.key);
    const compared =
      typeof leftValue === "number" && typeof rightValue === "number"
        ? leftValue - rightValue
        : String(leftValue).localeCompare(String(rightValue));
    if (compared !== 0) return sort.direction === "asc" ? compared : -compared;
    return left.id.localeCompare(right.id);
  });
  const filtersActive = Boolean(
    query.trim() ||
      dateFilter !== "all" ||
      merchantFilter.trim() ||
      categoryFilter !== "all" ||
      statusFilter !== "all" ||
      amountFilter !== "all",
  );
  const dateOptions = Array.from(
    new Set(scopedTransactions.map((transaction) => transaction.date)),
  ).sort((left, right) => right.localeCompare(left));
  const categoryOptions = Array.from(
    new Set(
      scopedTransactions
        .map((transaction) => transaction.category)
        .filter(Boolean),
    ),
  ).sort((left, right) => left.localeCompare(right));
  const uncategorised = scopedTransactions.filter(
    (transaction) =>
      transaction.source === "bank" &&
      !transaction.category &&
      !transaction.excluded,
  ).length;

  async function refresh() {
    await reload();
    setNonce((value) => value + 1);
  }

  function changeSort(key: SortKey) {
    setSort((current) =>
      current.key === key
        ? {
            key,
            direction: current.direction === "asc" ? "desc" : "asc",
          }
        : {
            key,
            direction: key === "date" || key === "amount" ? "desc" : "asc",
          },
    );
  }

  function clearFilters() {
    setQuery("");
    setDateFilter("all");
    setMerchantFilter("");
    setCategoryFilter("all");
    setStatusFilter("all");
    setAmountFilter("all");
  }

  function sortHeader(key: SortKey, label: string) {
    const active = sort.key === key;
    return (
      <th
        scope="col"
        aria-sort={
          active
            ? sort.direction === "asc"
              ? "ascending"
              : "descending"
            : "none"
        }
        className={key === "amount" ? "tx-amount" : undefined}
      >
        <button
          type="button"
          className="finance-sort"
          onClick={() => changeSort(key)}
          aria-label={`Sort by ${label.toLowerCase()}`}
        >
          {label}
          {active ? (
            sort.direction === "asc" ? (
              <ChevronUp aria-hidden="true" />
            ) : (
              <ChevronDown aria-hidden="true" />
            )
          ) : (
            <ChevronsUpDown aria-hidden="true" />
          )}
        </button>
      </th>
    );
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

  async function syncBank(id: string) {
    setBusy(true);
    setActionError("");
    try {
      const response = await fetch(`/api/finance/connections/${id}/sync`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
      });
      if (!response.ok) throw new Error();
      await refresh();
    } catch {
      setActionError("The bank sync failed. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function disconnectBank(id: string) {
    setBusy(true);
    setActionError("");
    try {
      const response = await fetch(`/api/finance/connections/${id}`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
      });
      if (!response.ok) throw new Error();
      await refresh();
      setConfirming(null);
    } catch {
      setActionError("The bank connection was not disconnected.");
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
          <button
            type="button"
            className="icon-btn"
            aria-label="Refresh finance"
            title="Refresh finance"
            onClick={() => void refresh()}
          >
            <RefreshCw aria-hidden="true" />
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
          <b>
            {scopedView
              ? minorMoney(scoped.income)
              : (totals?.income ?? money(0))}
          </b>
        </div>
        <div>
          <small>Net spend</small>
          <b>
            {scopedView
              ? minorMoney(scoped.spend)
              : (totals?.spend ?? money(0))}
          </b>
        </div>
        <div>
          <small>Saved</small>
          <b>
            {scopedView
              ? minorMoney(scoped.savings)
              : (totals?.savings ?? money(0))}
          </b>
        </div>
        <div>
          <small>Pending</small>
          <b>
            {scopedView
              ? minorMoney(scoped.pending)
              : (totals?.pending ?? money(0))}
          </b>
        </div>
        <div>
          <small>{scopedView ? "Cash flow" : "After pending"}</small>
          <b>
            {scopedView
              ? minorMoney(scoped.cash)
              : (totals?.after_pending ?? money(0))}
          </b>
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
          {scopedView
            ? "Account view · budgets stay across all accounts"
            : overview?.connected
              ? overview.stale
                ? "Bank data is stale"
                : "Bank data is current"
              : data?.bank_sync_enabled
                ? "No bank connected"
                : "Manual entries only"}
        </span>
      </div>

      <div className="finance-toolbar">
        <label className="finance-account-filter">
          <span>Account</span>
          <select
            value={accountFilter}
            onChange={(event) => setAccountFilter(event.target.value)}
          >
            <option value="all">All accounts</option>
            {accounts.map((account) => (
              <option key={account.id} value={account.id}>
                {account.nickname || account.bank_name || "Account"}
              </option>
            ))}
          </select>
        </label>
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
          {sortedTransactions.length === scopedTransactions.length
            ? `${sortedTransactions.length} transactions`
            : `${sortedTransactions.length} of ${scopedTransactions.length}`}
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
                onClick={() => setAccountDialog({})}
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
              {data?.bank_sync_enabled ? (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setBankOpen(true)}
                >
                  <Landmark aria-hidden="true" /> Connect bank
                </button>
              ) : null}
            </div>
            {accounts.length ? (
              <ul className="finance-list finance-accounts">
                {accounts.map((account) => (
                  <li key={account.id} className="finance-account">
                    <Landmark aria-hidden="true" />
                    <div>
                      <b>{account.nickname || account.bank_name}</b>
                      <small>
                        {[
                          account.bank_name,
                          account.sort_code
                            ? `sort ${formatSortCode(account.sort_code)}`
                            : "",
                          account.account_last4
                            ? `•••• ${account.account_last4}`
                            : "",
                          account.kind,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </small>
                    </div>
                    <span>{account.currency}</span>
                    <div className="finance-account-controls">
                      <button
                        type="button"
                        className="finance-account-edit"
                        aria-label={`Edit ${account.nickname || account.bank_name}`}
                        onClick={() => setAccountDialog({ account })}
                      >
                        <Pencil aria-hidden="true" />
                      </button>
                      {confirming === `account:${account.id}` ? (
                        <>
                          <button
                            type="button"
                            className="danger"
                            disabled={busy}
                            onClick={() =>
                              void remove(
                                `/api/finance/accounts/${account.id}`,
                                `account:${account.id}`,
                              )
                            }
                          >
                            Delete data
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
                          className="finance-account-edit"
                          aria-label={`Delete ${account.nickname || account.bank_name} and its finance data`}
                          onClick={() => setConfirming(`account:${account.id}`)}
                        >
                          <Trash2 aria-hidden="true" />
                        </button>
                      )}
                    </div>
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
            {connections.length ? (
              <div className="finance-connections">
                {connections.map((connection) => (
                  <div className="finance-connection" key={connection.id}>
                    <span
                      className={`finance-conn-dot ${connection.status}`}
                      aria-hidden="true"
                    />
                    <div className="finance-connection-info">
                      <b>{connection.bank_name}</b>
                      <small>
                        {connectionStatusLabel(connection)} ·{" "}
                        {connection.environment === "sandbox"
                          ? "Sandbox"
                          : "Live"}
                      </small>
                      {connection.last_error ? (
                        <em className="finance-conn-error">
                          {connection.last_error}
                        </em>
                      ) : null}
                    </div>
                    <div className="finance-connection-actions">
                      {connection.status === "active" ? (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void syncBank(connection.id)}
                          aria-label={`Sync ${connection.bank_name}`}
                        >
                          <RefreshCw aria-hidden="true" /> Sync
                        </button>
                      ) : null}
                      {confirming === `connection:${connection.id}` ? (
                        <>
                          <button
                            type="button"
                            className="danger"
                            disabled={busy}
                            onClick={() => void disconnectBank(connection.id)}
                          >
                            Disconnect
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
                          onClick={() =>
                            setConfirming(`connection:${connection.id}`)
                          }
                          disabled={busy}
                        >
                          Disconnect
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
            <p className="finance-note">
              {data?.bank_sync_enabled
                ? connections.some(
                    (connection) => connection.status === "active",
                  )
                  ? "Bank sync is read-only. Use Sync to refresh balances and transactions."
                  : "Connect a bank to read balances and transactions. Personal HQ never asks for your bank password."
                : "Live bank sync is not connected in this build. Manual entries and CSV statements work now; Enable Banking is the next adapter."}
            </p>
          </section>

          <section className="finance-panel wide">
            <header>
              <h2>Transactions</h2>
              <span>
                {filtersActive
                  ? `${sortedTransactions.length} of ${scopedTransactions.length}`
                  : matches.length}
              </span>
            </header>
            {scopedTransactions.length ? (
              <fieldset className="finance-filters">
                <legend className="sr-only">Transaction filters</legend>
                <label>
                  Date
                  <select
                    value={dateFilter}
                    onChange={(event) => setDateFilter(event.target.value)}
                  >
                    <option value="all">All dates</option>
                    {dateOptions.map((date) => (
                      <option key={date} value={date}>
                        {shortDate(date)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Merchant
                  <input
                    value={merchantFilter}
                    placeholder="Filter merchant"
                    onChange={(event) => setMerchantFilter(event.target.value)}
                  />
                </label>
                <label>
                  Category
                  <select
                    value={categoryFilter}
                    onChange={(event) => setCategoryFilter(event.target.value)}
                  >
                    <option value="all">All categories</option>
                    <option value="uncategorised">Uncategorised</option>
                    {categoryOptions.map((category) => (
                      <option key={category} value={category}>
                        {category}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Status
                  <select
                    value={statusFilter}
                    onChange={(event) => setStatusFilter(event.target.value)}
                  >
                    <option value="all">All statuses</option>
                    <option value="booked">Booked</option>
                    <option value="pending">Pending</option>
                  </select>
                </label>
                <label>
                  Type
                  <select
                    value={amountFilter}
                    onChange={(event) => setAmountFilter(event.target.value)}
                  >
                    <option value="all">All amounts</option>
                    <option value="debit">Debits</option>
                    <option value="credit">Credits</option>
                  </select>
                </label>
                {filtersActive ? (
                  <button
                    type="button"
                    className="secondary finance-clear"
                    onClick={clearFilters}
                  >
                    Clear filters
                  </button>
                ) : null}
              </fieldset>
            ) : null}
            {sortedTransactions.length ? (
              <div className="finance-table-wrap">
                <table className="finance-table">
                  <caption className="sr-only">
                    Transactions for {month}
                  </caption>
                  <thead>
                    <tr>
                      {sortHeader("date", "Date")}
                      {sortHeader("merchant", "Merchant")}
                      {sortHeader("account", "Account")}
                      {sortHeader("category", "Category")}
                      {sortHeader("status", "Status")}
                      {sortHeader("amount", "Amount")}
                    </tr>
                  </thead>
                  <tbody>
                    {sortedTransactions.map((transaction) => {
                      const debit = isDebit(transaction);
                      const pending = transaction.status === "pending";
                      return (
                        <tr key={transaction.id}>
                          <td className="tx-date">
                            <time
                              dateTime={transaction.date}
                              title={transaction.date}
                            >
                              {shortDate(transaction.date)}
                            </time>
                          </td>
                          <td className="tx-merchant">
                            <b>{transaction.merchant}</b>
                          </td>
                          <td className="tx-account">
                            {transaction.account_name || "—"}
                          </td>
                          <td className="tx-category">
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
                            ) : (
                              <span
                                className="tx-category-label"
                                data-empty={!transaction.category || undefined}
                              >
                                {transaction.category || "Uncategorised"}
                              </span>
                            )}
                          </td>
                          <td className="tx-status">
                            <span
                              className={`finance-status ${pending ? "pending" : "booked"}`}
                            >
                              <i aria-hidden="true" />
                              {pending ? "Pending" : "Booked"}
                            </span>
                          </td>
                          <td
                            className={`tx-amount ${debit ? "debit" : "credit"}`}
                          >
                            {debit ? "−" : "+"}
                            {money(transaction.gbp_minor / 100)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : query || filtersActive ? (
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
      {accountDialog ? (
        <AccountDialog
          account={accountDialog.account}
          onClose={() => setAccountDialog(null)}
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
      {bankOpen ? (
        <BankConnectDialog onClose={() => setBankOpen(false)} />
      ) : null}
    </section>
  );
}
