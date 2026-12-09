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
  /** Who made it (admins see everyone's projects). */
  owner_name?: string;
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

// AI helper: people describe what they want; the AI proposes edits ("ops"). Nothing is saved or started by it:
// Apply PUTs graph_after (and the name of a rename_project op); Undo throws it away.
export type AssistantRole = "user" | "assistant";

export interface AssistantMessage {
  role: AssistantRole;
  content: string; // at most 4000 characters
}

export interface AddStepOp {
  op: "add_step";
  type: NodeTypeId;
  after: string | null; // placed after this step (or last) and connected
  config: Record<string, unknown>;
}

export interface RemoveStepOp {
  op: "remove_step";
  node_id: string;
}

export interface SetConfigOp {
  op: "set_config";
  node_id: string;
  config: Record<string, unknown>; // merged into the step's config; null = Auto
}

export interface RenameProjectOp {
  op: "rename_project";
  name: string;
}

export type GraphOp = AddStepOp | RemoveStepOp | SetConfigOp | RenameProjectOp;

export interface AssistantRequest {
  messages: AssistantMessage[]; // at most 30; the last one is the person's
  graph: Graph; // the canvas as it is now, unsaved edits included
}

export interface AssistantReply {
  reply: string;
  ops: GraphOp[];
  graph_after: Graph | null; // null when ops is empty
  problems: Problem[];
  cost_usd: number;
}

export interface DraftRequest {
  description: string; // 3 to 2000 characters
}

export interface DraftReply {
  reply: string;
  template_id: TemplateId;
  name: string;
  graph: Graph;
  cost_usd: number;
}
