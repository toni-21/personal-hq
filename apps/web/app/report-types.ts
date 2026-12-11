export type ReportKind = "daily" | "weekly";

export type ReportSource = {
  url: string;
  title: string;
};

export type Report = {
  id: string;
  kind: ReportKind;
  title: string;
  body: string;
  summary: string;
  sources: ReportSource[];
  period_start: string | null;
  period_end: string | null;
  cost_usd: number;
  prompt_tokens: number;
  completion_tokens: number;
  created_at: string;
};

export type Failure = {
  id: string;
  workflow: string;
  message: string;
  created_at: string;
  resolved: boolean;
};
