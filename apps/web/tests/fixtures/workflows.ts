// Realistic sample API data for the M5 canvas UI while the API is built.
// NODE_TYPES / TEMPLATES / MODELS come from the API's registry (workflow-registry.json, kept current by pytest).
import type { ModelCard } from "@/lib/runs-types";
import type { CheckResult, NodeType, Template, WorkflowOut, WorkflowSummary } from "@/lib/workflow-types";
import registry from "./workflow-registry.json";

export const NODE_TYPES = registry.node_types as NodeType[];
export const TEMPLATES = registry.templates as Template[];
export const MODELS = registry.models as ModelCard[];

const t = "2026-12-11T09:00:00Z";
const support = TEMPLATES.find((x) => x.id === "support_bot")!;

export const WORKFLOW: WorkflowOut = {
  id: "wf_9c1e", name: "Support helper", template_id: "support_bot", n_runs: 0, last_run_id: null,
  created_at: t, updated_at: t,
  graph: {
    ...support.graph,
    nodes: support.graph.nodes.map((n) => (n.type === "data" ? { ...n, config: { dataset_id: "ds_1" } } : n)),
  },
};

export const WORKFLOWS: WorkflowSummary[] = [
  { id: "wf_9c1e", name: "Support helper", template_id: "support_bot", n_runs: 2, last_run_id: "run_7f3a",
    created_at: t, updated_at: t },
  { id: "wf_2b77", name: "Shop FAQ", template_id: "answer_questions", n_runs: 0, last_run_id: null,
    created_at: "2026-12-08T09:00:00Z", updated_at: "2026-12-08T09:00:00Z" },
];

const DECISION = {
  model_id: "llama-3.2-3b", method: "qlora" as const, objective: "sft" as const, engine: "unsloth" as const,
  epochs: 3, max_seq_len: 2048, lora_r: 16, learning_rate: 0.0002, batch_size: 2, grad_accum: 4,
  explanations: ["Using the Small & cheap brain because you have 588 examples and a $5.00 budget."],
  stepped_down: [],
};

export const CHECK_OK: CheckResult = {
  problems: [],
  nodes: {
    n1: { summary: "Support handbook · 588 examples", explanations: [] },
    n2: { summary: "Auto: Small & cheap", explanations: DECISION.explanations },
    n3: { summary: "Standard · 3 passes", explanations: ["Going through your examples 3 times because there are fewer than 2,000."] },
    n4: { summary: "RTX 4090 · about $0.80", explanations: ["Using an RTX 4090 at $0.35 an hour: the lowest total price."] },
  },
  estimate: {
    gpu_name: "RTX 4090", dph_usd: 0.35, hours: 0.75, usd: 0.8, usd_high: 1.1,
    explanations: ["Using an RTX 4090 at $0.35 an hour: the lowest total price."],
    fits_run_cap: true, remaining_budget_usd: 18.2, fits_monthly_budget: true, decision: DECISION,
  },
  decision: DECISION,
  can_start: true,
};

export const CHECK_PROBLEMS: CheckResult = {
  problems: [
    { node_id: "n1", field: "dataset_id", code: "needs_value",
      message: "Pick a training file, or make one from your documents.", fix: null },
    { node_id: "n2", field: "model_id", code: "over_budget",
      message: "This training could cost up to $6.40, more than the $5.00 you allowed.",
      fix: { label: "Use a smaller brain", set_config: { model_id: "llama-3.2-3b" }, add_node: null } },
    { node_id: null, field: null, code: "missing_step", message: "Add a Teach step so your AI can learn.",
      fix: { label: "Add it for me", set_config: null, add_node: "teach" } },
  ],
  nodes: {},
  estimate: null,
  decision: null,
  can_start: false,
};
