// Realistic sample API data for the M4 UI while the API is built.
import type { BuildOut, ExampleOut, GenEstimate } from "@/lib/builds-types";

const t = "2026-12-10T09:00:00Z";
export const BUILD_DRAFT: BuildOut = {
  id: "bld_1a2b", name: "Support handbook", goal: "support_bot", status: "ready",
  sources: [
    { id: "src_1", kind: "file", name: "handbook.pdf", status: "ready", n_pages: 42, n_chars: 98_000, error: null },
    { id: "src_2", kind: "file", name: "returns.docx", status: "ready", n_pages: null, n_chars: 12_400, error: null },
    { id: "src_3", kind: "file", name: "scan.pdf", status: "failed", n_pages: 3, n_chars: 0,
      error: "This PDF looks like scanned pictures of pages, so its text can't be read yet. Try a PDF with real text." },
    { id: "src_4", kind: "url", name: "https://example.com/faq", status: "extracting", n_pages: null, n_chars: 0, error: null },
  ],
  n_chunks: 64, n_examples: 0, n_test: 0, n_flagged: 0, target_examples: null, progress: null, gen_cost_usd: 0,
  error: null, error_detail: null, dataset_id: null, created_at: t, updated_at: t,
};

export const ESTIMATE: GenEstimate = {
  n_examples: 600, n_pages: 42, usd: 0.35, usd_high: 0.5, minutes: 6, model: "claude-haiku-5-5",
  explanations: ["About 10 examples from each part of your files.", "20 examples are kept aside to compare answers before and after training."],
  remaining_budget_usd: 18.2, fits_monthly_budget: true,
};

export const BUILD_GENERATING: BuildOut = { ...BUILD_DRAFT, status: "generating", progress: 0.42, gen_cost_usd: 0.14, n_examples: 252 };

export const BUILD_REVIEWING: BuildOut = {
  ...BUILD_DRAFT, status: "reviewing", progress: 1, gen_cost_usd: 0.33, n_examples: 588, n_test: 20, n_flagged: 14,
};

export const EXAMPLES: ExampleOut[] = [
  { id: 1, rating: 0, is_test: false, origin: "generated", issues: [], source_name: "handbook.pdf",
    messages: [
      { role: "user", content: "Hi, I ordered the wrong size. Can I swap it?" },
      { role: "assistant", content: "Of course! You can swap any item within 30 days. Go to My orders, choose the item and press Exchange." },
    ] },
  { id: 2, rating: 1, is_test: true, origin: "generated", issues: [], source_name: "returns.docx",
    messages: [
      { role: "user", content: "How long do refunds take?" },
      { role: "assistant", content: "Refunds reach your card within 5 to 7 working days after we receive the item." },
    ] },
  { id: 3, rating: 0, is_test: false, origin: "generated", issues: ["not_in_source"], source_name: "handbook.pdf",
    messages: [
      { role: "user", content: "Do you ship to Mars?" },
      { role: "assistant", content: "Yes, delivery to Mars takes 3 days." },
    ] },
  { id: 4, rating: -1, is_test: false, origin: "edited", issues: ["personal_info"], source_name: "handbook.pdf",
    messages: [
      { role: "user", content: "Who do I call?" },
      { role: "assistant", content: "Call Dara on 012 345 678." },
    ] },
];
