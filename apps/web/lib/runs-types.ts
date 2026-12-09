// API shapes for datasets, estimates and runs. Mirrors apps/api/src/tuneflow_api/runs/schemas.py by hand;
// apps/api/tests/test_m3_contracts.py checks the field names match. Change both together.

export type RunPhase =
  | "queued" | "provisioning" | "booting" | "training" | "checking" | "exporting" | "saving"
  | "ready" | "failed" | "cancelled";
export const ACTIVE_PHASES: RunPhase[] = ["queued", "provisioning", "booting", "training", "checking", "exporting", "saving"];
export const FINAL_PHASES: RunPhase[] = ["ready", "failed", "cancelled"];

export type Effort = "quick" | "standard" | "thorough";
export type DataFormat = "chat" | "instruction" | "preference" | "text";

export interface ModelCard {
  id: string;
  label: string;
  hint: string;
  hf_id: string;
  size_b: number;
  min_vram_gb: number;
  license: string;
}

export interface DatasetOut {
  id: string;
  filename: string;
  format: DataFormat;
  n_examples: number;
  n_tokens: number;
}

export interface EstimateRequest {
  dataset_id: string;
  model_id: string;
  effort: Effort;
}

export interface Estimate {
  gpu_name: string;
  dph_usd: number;
  hours: number;
  usd: number;
  usd_high: number;
  explanations: string[];
  fits_run_cap: boolean;
  remaining_budget_usd: number;
  fits_monthly_budget: boolean;
}

/** GET /api/runs/limits: what a new training must fit, readable by everyone signed in. */
export interface RunLimits {
  run_max_spend_usd: number;
  remaining_budget_usd: number;
  /** GPU demo mode: no real GPU is rented and nothing is charged. */
  demo_gpu: boolean;
}

export interface NewRun {
  name: string;
  dataset_id: string;
  model_id: string;
  effort: Effort;
  max_spend_usd: number;
  hf_repo: string | null;
}

export interface RunFailure {
  code: string;
  title: string;
  message: string;
  detail: string | null;
}

export interface ArtifactOut {
  kind: string;
  uri: string;
  size_bytes: number | null;
  meta: Record<string, unknown>;
}

export interface MetricPoint {
  step: number;
  loss: number | null;
  eval_loss: number | null;
}

export interface RunSummary {
  id: string;
  name: string;
  status: RunPhase;
  model_id: string;
  model_label: string;
  owner_name: string;
  created_at: string;
  finished_at: string | null;
  spent_usd: number;
  cost_cap_usd: number;
  progress: number | null;
}

export interface RunDetail extends RunSummary {
  stage: string | null;
  effort: Effort;
  dataset_name: string | null;
  gpu_name: string | null;
  dph_usd: number | null;
  eta_seconds: number | null;
  started_at: string | null;
  estimate: Estimate | null;
  failure: RunFailure | null;
  artifacts: ArtifactOut[];
  metrics: MetricPoint[];
  hf_repo: string | null;
  can_cancel: boolean;
  /** Parts that could not be made although the run succeeded, e.g. ["export_gguf"]. */
  skipped: string[];
}

export interface RunEventOut {
  seq: number;
  ts: string;
  kind: "status" | "log" | "metric" | "artifact" | "failure" | "heartbeat";
  data: Record<string, unknown>;
}
