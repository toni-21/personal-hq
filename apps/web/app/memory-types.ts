export type MemoryKind = "user" | "context";

export type Memory = {
  id: string;
  content: string;
  type: MemoryKind;
  path: string | null;
  meta: Record<string, unknown>;
  created_at?: number | string | null;
  updated_at?: number | string | null;
};
