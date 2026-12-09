// Realistic sample API data for UI tests (Vitest and Playwright route mocks) while the M3 API is built.
import type { DatasetOut, Estimate, ModelCard, RunDetail, RunEventOut, RunSummary } from "@/lib/runs-types";

export const MODELS: ModelCard[] = [
  { id: "llama-3.2-3b", label: "Small & cheap", hint: "Fast and low-cost. Good for focused tasks and small data.",
    hf_id: "unsloth/Llama-3.2-3B-Instruct", size_b: 3, min_vram_gb: 12, license: "Llama 3.2 Community" },
  { id: "qwen-2.5-7b", label: "Balanced", hint: "A good mix of quality and cost for most projects.",
    hf_id: "unsloth/Qwen2.5-7B-Instruct", size_b: 7, min_vram_gb: 16, license: "Apache-2.0" },
  { id: "qwen-2.5-14b", label: "Smart", hint: "Best answers, costs more and takes longer.",
    hf_id: "unsloth/Qwen2.5-14B-Instruct", size_b: 14, min_vram_gb: 24, license: "Apache-2.0" },
];

export const DATASET: DatasetOut = { id: "ds_7f3a", filename: "support-faq.jsonl", format: "chat", n_examples: 640, n_tokens: 182_000 };

export const ESTIMATE: Estimate = {
  gpu_name: "RTX 4090", dph_usd: 0.42, hours: 0.75, usd: 0.32, usd_high: 0.55,
  explanations: [
    "Using an RTX 4090 because it is the cheapest machine with enough memory for this model.",
    "Training 3 rounds over your 640 examples, which suits a small file.",
  ],
  fits_run_cap: true, remaining_budget_usd: 18.2, fits_monthly_budget: true,
};

const base = {
  model_id: "llama-3.2-3b", model_label: "Small & cheap", owner_name: "Sokha", effort: "standard" as const,
  dataset_name: "support-faq.jsonl", hf_repo: null, estimate: ESTIMATE,
};

export const RUN_TRAINING: RunDetail = {
  ...base, id: "run_a1b2c3", name: "Support bot v1", status: "training", stage: "load_and_train",
  created_at: "2026-12-10T08:00:00Z", started_at: "2026-12-10T08:01:10Z", finished_at: null,
  spent_usd: 0.14, cost_cap_usd: 2, progress: 0.38, eta_seconds: 1500, gpu_name: "RTX 4090", dph_usd: 0.42,
  failure: null, artifacts: [], can_cancel: true, skipped: [],
  metrics: [1, 10, 20, 30, 40, 50, 60].map((step, i) => ({ step, loss: 2.1 - i * 0.22, eval_loss: null })),
};

export const RUN_READY: RunDetail = {
  ...base, id: "run_d4e5f6", name: "Support bot v0", status: "ready", stage: "upload",
  created_at: "2026-12-09T10:00:00Z", started_at: "2026-12-09T10:01:00Z", finished_at: "2026-12-09T10:48:00Z",
  spent_usd: 0.33, cost_cap_usd: 2, progress: 1, eta_seconds: null, gpu_name: "RTX 4090", dph_usd: 0.42,
  failure: null, can_cancel: false, skipped: [], hf_repo: "my-team/support-bot",
  metrics: [1, 50, 100, 150].map((step, i) => ({ step, loss: 2 - i * 0.4, eval_loss: i === 3 ? 0.9 : null })),
  artifacts: [
    { kind: "gguf", uri: "https://huggingface.co/my-team/support-bot", size_bytes: 2_019_876_543, meta: { quant: "q4_k_m" } },
    { kind: "compare", uri: "file:///work/compare.json", size_bytes: 8_200, meta: { questions: 20 } },
  ],
};

export const RUN_FAILED: RunDetail = {
  ...base, id: "run_0f9e8d", name: "Brand voice test", status: "failed", stage: "load_and_train",
  created_at: "2026-12-08T14:00:00Z", started_at: "2026-12-08T14:02:00Z", finished_at: "2026-12-08T14:20:00Z",
  spent_usd: 0.12, cost_cap_usd: 1, progress: 0.2, eta_seconds: null, gpu_name: "RTX 3090", dph_usd: 0.25,
  can_cancel: false, skipped: [], metrics: [], artifacts: [],
  failure: {
    code: "out_of_memory", title: "The GPU ran out of memory",
    message: "This model and data needed more GPU memory than the rented machine had. Try again with a smaller model or the Quick effort, or raise the spending limit so a bigger GPU can be chosen.",
    detail: "CUDA out of memory. Tried to allocate 2.00 GiB",
  },
};

export const RUN_LIST: RunSummary[] = [RUN_TRAINING, RUN_READY, RUN_FAILED].map(
  ({ id, name, status, model_id, model_label, owner_name, created_at, finished_at, spent_usd, cost_cap_usd, progress }) =>
    ({ id, name, status, model_id, model_label, owner_name, created_at, finished_at, spent_usd, cost_cap_usd, progress }),
);

export const EVENTS: RunEventOut[] = [
  { seq: 0, ts: "2026-12-10T08:01:30Z", kind: "status", data: { status: "starting", message: "" } },
  { seq: 1, ts: "2026-12-10T08:01:31Z", kind: "log", data: { level: "info", line: "Downloading unsloth/Llama-3.2-3B-Instruct" } },
  { seq: 2, ts: "2026-12-10T08:04:02Z", kind: "status", data: { status: "load_and_train", message: "" } },
  { seq: 3, ts: "2026-12-10T08:05:00Z", kind: "metric", data: { step: 10, values: { loss: 1.88, progress: 0.06 } } },
  { seq: 4, ts: "2026-12-10T08:05:30Z", kind: "log", data: { level: "warning", line: "Padding side set to right" } },
];
