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

export type FinanceData = {
  entries: Entry[];
  budgets: Budget[];
  goals: Goal[];
};
