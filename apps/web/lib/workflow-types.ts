// Canvas API shapes. Mirrors apps/api/src/tuneflow_api/workflows/schemas.py by hand;
// apps/api/tests/test_m5_contracts.py checks the field names match. Change both together.
import type { Decision, Estimate } from "@/lib/runs-types";

export type NodeTypeId = "data" | "brain" | "teach" | "compute" | "check" | "save_hf" | "save_gguf";
export type Category = "data" | "brain" | "teach" | "compute" | "check" | "save";
export type FieldKind = "select" | "slider" | "number" | "money" | "toggle" | "text" | "dataset" | "model";
export type TemplateId = "answer_questions" | "brand_voice" | "support_bot" | "extract_classify" | "custom";
export type ProblemCode =
  | "missing_step"
  | "duplicate_step"
  | "not_connected"
  | "needs_value"
  | "bad_value"
  | "over_budget"
  | "not_ready";

export interface Option {
  value: string;
  label: string;
  hint: string | null;
}

export interface NodeField {
  key: string;
  label: string;
  help: string | null;
  kind: FieldKind;
  group: "simple" | "advanced";
  default: unknown;
  auto_allowed: boolean;
  options: Option[] | null;
  min: number | null;
  max: number | null;
  step: number | null;
  unit: string | null;
  placeholder: string | null;
}

export interface NodeType {
  type: NodeTypeId;
  category: Category;
  label: string;
  help: string;
  icon: string;
  required: boolean;
  max_count: number;
  order: number;
  fields: NodeField[];
}

export interface Position {
  x: number;
  y: number;
}

export interface GraphNode {
  id: string;
  type: NodeTypeId;
  position: Position;
  config: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
}

export interface Graph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface Template {
  id: TemplateId;
  label: string;
  hint: string;
  icon: string;
  graph: Graph;
}

export interface NewWorkflow {
  name: string;
  template_id: TemplateId;
}

export interface WorkflowUpdate {
  name?: string | null;
  graph?: Graph | null;
}

export interface WorkflowSummary {
  id: string;
  name: string;
  template_id: TemplateId;
  n_runs: number;
  last_run_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkflowOut extends WorkflowSummary {
  graph: Graph;
}

export interface Fix {
  label: string;
  set_config: Record<string, unknown> | null;
  add_node: NodeTypeId | null;
}

export interface Problem {
  node_id: string | null;
  field: string | null;
  code: ProblemCode;
  message: string;
  fix: Fix | null;
}

export interface NodeStatus {
  summary: string | null;
  explanations: string[];
}

export interface CheckRequest {
  graph: Graph | null;
}

export interface CheckResult {
  problems: Problem[];
  nodes: Record<string, NodeStatus>;
  estimate: Estimate | null;
  decision: Decision | null;
  can_start: boolean;
}

export interface StartRequest {
  seen_usd_high: number;
}
