export type EntryKind = "income" | "expense" | "saving";

export type Entry = {
  id: string;
  kind: EntryKind;
  amount: number;
  category: string;
  note: string;
  occurred_on: string;
  created_at: string;
};

export type Budget = {
  id: string;
  category: string;
  monthly_limit: number;
  updated_at: string;
};

export type Goal = {
  id: string;
  name: string;
  target_amount: number;
  saved_amount: number;
  target_date: string | null;
  updated_at: string;
};

export type Account = {
  id: string;
  bank_name: string;
  nickname: string;
  masked_id: string;
  holder_name: string;
  sort_code: string;
  account_last4: string;
  iban_last4: string;
  currency: string;
  kind: "current" | "savings" | "credit";
  active: boolean;
  connection_id: string | null;
  updated_at: string;
};

export type Transaction = {
  id: string;
  source: "manual" | "bank";
  kind: "purchase" | "refund" | "income" | "saving" | "fee" | "transfer";
  status: "pending" | "booked";
  date: string;
  booked_on: string | null;
  value_on: string;
  amount_minor: number;
  currency: string;
  gbp_minor: number;
  fx_rate: number | null;
  merchant: string;
  reference: string;
  category: string;
  note: string;
  excluded: boolean;
  excluded_reason: string;
  review_state: "new" | "categorised" | "excluded" | "review";
  account_id: string | null;
  account_name: string;
};

export type BudgetStatus = {
  id: string;
  category: string;
  month: string;
  limit_minor: number;
  carry_minor: number;
  effective_limit_minor: number;
  booked_minor: number;
  pending_minor: number;
  remaining_minor: number;
  after_pending_minor: number;
  percent: number | null;
  closed: boolean;
  limit: string;
  carry: string;
  effective_limit: string;
  booked: string;
  pending: string;
  remaining: string;
  after_pending: string;
};

export type CategoryStatus = {
  category: string;
  booked_minor: number;
  pending_minor: number;
  booked: string;
  pending: string;
};

export type FinanceOverview = {
  month: string;
  currency: string;
  account_count: number;
  connected: boolean;
  last_sync_at: string | null;
  stale: boolean;
  days_left: number;
  totals: {
    income_minor: number;
    spend_minor: number;
    savings_minor: number;
    cash_surplus_minor: number;
    budget_limit_minor: number;
    remaining_minor: number;
    pending_minor: number;
    after_pending_minor: number;
    unbudgeted_minor: number;
    income: string;
    spend: string;
    savings: string;
    cash_surplus: string;
    budget_limit: string;
    remaining: string;
    pending: string;
    after_pending: string;
    unbudgeted: string;
  };
  budgets: BudgetStatus[];
  unbudgeted: CategoryStatus[];
};

export type Connection = {
  id: string;
  bank_name: string;
  country: string;
  environment: "sandbox" | "production" | string;
  status: "pending" | "active" | "expired" | "disconnected" | "error" | string;
  expires_at: string | null;
  last_sync_at: string | null;
  last_success_at: string | null;
  last_error: string;
};

export type FinanceData = {
  entries: Entry[];
  budgets: Budget[];
  goals: Goal[];
  accounts: Account[];
  connections: Connection[];
  bank_sync_enabled: boolean;
  transactions: Transaction[];
  overview: FinanceOverview;
};
