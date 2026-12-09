// Plain words for the review screen: who is speaking, what the quality checks found, and the filter tabs.

import type { ExampleFilter, IssueCode, Role } from "@/lib/builds-types";

/** Who said a turn, in plain words (never "user" / "assistant"). */
export const ROLE_LABEL: Record<Role, string> = {
  system: "Background note",
  user: "Customer",
  assistant: "Your AI",
};

/** What a quality check found, as a short chip, with a longer explanation for its tooltip. */
export const ISSUE: Record<IssueCode, { label: string; hint: string }> = {
  duplicate: { label: "Maybe a repeat", hint: "Another example looks almost the same as this one." },
  not_in_source: { label: "Not found in your files", hint: "The answer says things your files don't seem to say. Check it's true." },
  too_short: { label: "Very short", hint: "This answer is very short. A fuller answer teaches your AI more." },
  too_long: { label: "Very long", hint: "This example is very long. Shorter examples are easier to learn from." },
  personal_info: { label: "Might contain personal details", hint: "This may include a name, phone number or email. Remove it if it's private." },
};

export const FILTERS: { id: ExampleFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "flagged", label: "Need a look" },
  { id: "test", label: "Test questions" },
  { id: "liked", label: "Liked" },
  { id: "disliked", label: "Disliked" },
];

export const PAGE_SIZE = 50;
/** The fewest examples a training can use. */
export const MIN_EXAMPLES = 10;
/** How many new examples "More like this" asks for. */
export const MORE_N = 5;
/** How long a deleted example can be brought back before it is deleted for real. */
export const UNDO_MS = 5000;

/** About what "More like this" costs: this build's cost per example so far, times `n`; never under one cent. */
export function moreCost(genCostUsd: number, nExamples: number, n = MORE_N): number {
  const each = nExamples > 0 ? genCostUsd / nExamples : 0;
  return Math.max(0.01, Math.round(each * n * 100) / 100);
}
