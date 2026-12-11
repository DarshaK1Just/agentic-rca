export type Hypothesis = {
  event_id: number;
  score?: number;
  title?: string;
  mechanism?: string;
  component?: string;
  failure_class?: string;
  reasons?: string[];
  contradictions?: string[];
  evidence_gaps?: string[];
  next_checks?: string[];
};
export type Evidence = {
  event_id: number;
  ts: string;
  level: string;
  component: string;
  message: string;
  source_file: string;
  raw_line_no: number;
  stack_trace?: string;
  role?: string;
};
export type Result = {
  query: string;
  answer: string;
  tenant: string;
  window: string[];
  evidence: Evidence[];
  notes: string[];
  trigger_id?: number;
  stats?: {
    events?: number;
    distinct_templates?: number;
    ingest_seconds?: number;
  };
  warnings?: string[];
  narrative?: string;
  llm_used?: boolean;
  sources?: string[];
  hypotheses?: Hypothesis[];
};
export type Args = {
  pending?: boolean;
  files: { id: string; name: string; size: number }[];
  selected: string[];
  query: string;
  result?: Result;
  tenants: {
    tenant: string;
    events: number;
    errors: number;
    warnings: number;
  }[];
  history: { q: string; tenant: string; ts: string }[];
  ai_available: boolean;
  ai_enabled: boolean;
  vectors_enabled: boolean;
  error?: string;
  ingestion?: {
    state: "idle" | "queued" | "running" | "ready" | "failed" | "missing";
    error?: string;
    message?: string;
    progress?: number;
  };
};
