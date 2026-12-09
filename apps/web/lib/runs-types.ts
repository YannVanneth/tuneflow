// API shapes for datasets, estimates and runs. Mirrors apps/api/src/tuneflow_api/runs/schemas.py by hand;
// apps/api/tests/test_m3_contracts.py checks the field names match. Change both together.

export type RunPhase =
  | "queued" | "provisioning" | "preempted" | "booting" | "training" | "checking" | "exporting" | "saving"
  | "ready" | "failed" | "cancelled";
export const ACTIVE_PHASES: RunPhase[] = ["queued", "provisioning", "preempted", "booting", "training", "checking", "exporting", "saving"];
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
  /** When it was made (ISO), shown next to its name in training-file pickers. */
  created_at?: string | null;
}

export type TeachStyle = "facts" | "preference";
export type Speed = "cheapest" | "balanced" | "fastest";
export type Method = "qlora" | "lora";
export type GgufQuant = "q4_k_m" | "q5_k_m" | "q8_0";
export const AUTO = "auto";

/** "Advanced settings": null means Auto. Mirrors autopilot.AdvancedSettings. */
export interface AdvancedSettings {
  method: Method | null;
  epochs: number | null;
  learning_rate: number | null;
  lora_rank: number | null;
  max_seq_len: number | null;
  allow_interruptible?: boolean;
}

/** What Autopilot chose. Mirrors autopilot.Decision. */
export interface Decision {
  model_id: string;
  method: Method;
  objective: "sft" | "dpo";
  engine: "unsloth";
  epochs: number;
  max_seq_len: number;
  lora_r: number;
  learning_rate: number;
  batch_size: number;
  grad_accum: number;
  explanations: string[];
  stepped_down: string[];
}

/** What a person chose for a training; Autopilot fills in everything left Auto. model_id may be "auto". */
export interface RunChoices {
  dataset_id: string;
  model_id: string;
  effort: Effort;
  style?: TeachStyle;
  speed?: Speed;
  advanced?: Partial<AdvancedSettings>;
  gguf_quant?: GgufQuant | null;
  compare?: boolean;
}

export interface EstimateRequest extends RunChoices {
  max_spend_usd?: number | null;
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
  decision?: Decision | null;
  interruptible?: boolean;
  savings_usd?: number | null;
}

/** GET /api/runs/limits: what a new training must fit, readable by everyone signed in. */
export interface RunLimits {
  run_max_spend_usd: number;
  remaining_budget_usd: number;
  /** GPU demo mode: no real GPU is rented and nothing is charged. */
  demo_gpu: boolean;
}

export interface NewRun extends RunChoices {
  name: string;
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
  /** M5: the project it was started from; null from the simple form or once that project is deleted. */
  project_id?: string | null;
  project_name?: string | null;
  /** Autopilot's stored decision; null for trainings made before M5. */
  decision?: Decision | null;
  /** How many times an interruptible GPU was taken back and resumed so far (0..max_preemptions). */
  preemption_count?: number;
  max_preemptions?: number;
}

export interface RunEventOut {
  seq: number;
  ts: string;
  kind: "status" | "log" | "metric" | "artifact" | "failure" | "heartbeat";
  data: Record<string, unknown>;
}
