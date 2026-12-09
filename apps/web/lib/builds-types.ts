// API shapes for making training examples from files. Mirrors apps/api/src/tuneflow_api/builds/schemas.py by hand;
// apps/api/tests/test_m4_contracts.py checks the field names match. Change both together.
import type { DatasetOut } from "@/lib/runs-types";

export type GoalId = "answer_questions" | "brand_voice" | "support_bot" | "extract_classify";
export type BuildStatus = "draft" | "extracting" | "ready" | "generating" | "reviewing" | "failed";
export type SourceStatus = "pending" | "extracting" | "ready" | "failed";
export type SourceKind = "file" | "url";
export type Role = "system" | "user" | "assistant";
export type IssueCode = "duplicate" | "not_in_source" | "too_short" | "too_long" | "personal_info";
export type ExampleFilter = "all" | "test" | "flagged" | "liked" | "disliked";

export const GOALS: { id: GoalId; label: string; hint: string }[] = [
  { id: "answer_questions", label: "Answer questions about my documents", hint: "Questions people might ask, answered from your files." },
  { id: "brand_voice", label: "Talk in my brand's style", hint: "Replies and short texts written the way your files are written." },
  { id: "support_bot", label: "Customer support", hint: "Conversations between a customer and a helpful support person." },
  { id: "extract_classify", label: "Sort or pull out information", hint: "Examples of picking out details or putting text in a category." },
];
export const MAX_SOURCE_BYTES = 50 * 1024 * 1024;
export const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".html", ".htm"];

export interface NewBuild {
  name: string;
  goal: GoalId;
}

export interface SourceOut {
  id: string;
  kind: SourceKind;
  name: string;
  status: SourceStatus;
  n_pages: number | null;
  n_chars: number;
  error: string | null;
}

export interface UrlSource {
  url: string;
}

export interface GenEstimate {
  n_examples: number;
  n_pages: number;
  usd: number;
  usd_high: number;
  minutes: number;
  model: string;
  explanations: string[];
  remaining_budget_usd: number;
  fits_monthly_budget: boolean;
}

export interface BuildOut {
  id: string;
  name: string;
  goal: GoalId;
  status: BuildStatus;
  sources: SourceOut[];
  n_chunks: number;
  n_examples: number;
  n_test: number;
  n_flagged: number;
  target_examples: number | null;
  progress: number | null;
  gen_cost_usd: number;
  error: string | null;
  error_detail: string | null;
  dataset_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface GenerateRequest {
  target_examples: number | null;
}

export interface Message {
  role: Role;
  content: string;
}

export interface ExampleOut {
  id: number;
  messages: Message[];
  rating: number;
  is_test: boolean;
  origin: "generated" | "edited" | "manual";
  issues: IssueCode[];
  source_name: string | null;
}

export interface ExamplePage {
  items: ExampleOut[];
  total: number;
}

export interface ExamplePatch {
  messages?: Message[] | null;
  rating?: number | null;
  is_test?: boolean | null;
}

export interface MoreLikeThis {
  example_id: number;
  n: number;
}

export type ExportOut = DatasetOut;
