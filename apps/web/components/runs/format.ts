// Plain-words helpers for the runs list and run page: dollars, time left, and where a run is.

import { FINAL_PHASES, type RunPhase } from "@/lib/runs-types";

type T = (en: string, vars?: Record<string, string | number>) => string;
type Num = (n: number | string) => string;

/** Dollars with two decimals, e.g. "$0.14". `num` turns the digits into Khmer ones in Khmer mode. */
export function money(usd: number, num: Num = String): string {
  return `$${num((Math.round(usd * 100) / 100).toFixed(2))}`;
}

/** "about 25 minutes left", or null when nobody knows yet. */
export function etaInWords(seconds: number | null | undefined, t: T, num: Num = String): string | null {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return null;
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return t("less than a minute left");
  if (minutes === 1) return t("about 1 minute left");
  if (minutes < 60) return t("about {n} minutes left", { n: num(minutes) });
  const hours = Math.round((minutes / 60) * 2) / 2;
  if (hours === 1) return t("about 1 hour left");
  return t("about {n} hours left", { n: num(hours) });
}

export const isFinal = (s: RunPhase) => FINAL_PHASES.includes(s);

// The steps a person sees, in order. "queued" shows as the first step starting.
export const STEPS: { phase: RunPhase; label: string; hint: string }[] = [
  { phase: "provisioning", label: "Renting a GPU", hint: "Finding the cheapest computer that fits your training." },
  { phase: "booting", label: "Starting up", hint: "The computer is getting your AI and your examples ready." },
  { phase: "training", label: "Teaching your AI", hint: "Your AI is learning from your examples." },
  { phase: "checking", label: "Checking quality", hint: "Testing how well your AI answers now." },
  { phase: "exporting", label: "Preparing downloads", hint: "Packing your AI into files you can use." },
  { phase: "saving", label: "Saving", hint: "Saving your AI where you asked." },
  { phase: "ready", label: "Ready", hint: "All done. The computer has been switched off." },
];

// The runner's own stage names, mapped like the API's STAGE_TO_PHASE, so a failed run shows where it stopped.
const STAGE_TO_PHASE: Record<string, RunPhase> = {
  starting: "booting", prepare_data: "training", load_and_train: "training", evaluate: "checking",
  compare: "checking", merge: "exporting", export_gguf: "exporting", upload: "saving", succeeded: "ready",
};

export type StepState = "done" | "current" | "upcoming" | "failed" | "stopped";
export type Step = (typeof STEPS)[number] & { state: StepState };

export function phaseSteps(status: RunPhase, stage: string | null | undefined): Step[] {
  if (status === "ready") return STEPS.map((s) => ({ ...s, state: "done" }));
  const ended = status === "failed" || status === "cancelled";
  const at = ended ? (stage && STAGE_TO_PHASE[stage]) || "provisioning"
    : status === "queued" || status === "preempted" ? "provisioning" : status;
  const idx = Math.max(0, STEPS.findIndex((s) => s.phase === at));
  return STEPS.map((s, i) => ({
    ...s,
    state: i < idx ? "done" : i > idx ? "upcoming" : status === "failed" ? "failed" : status === "cancelled" ? "stopped" : "current",
  }));
}

export type BadgeTone = "neutral" | "running" | "review" | "done" | "error" | "brand";

/** The status badge: a short plain word and its colour. */
export function statusBadge(status: RunPhase): { label: string; tone: BadgeTone } {
  switch (status) {
    case "queued": return { label: "Waiting to start", tone: "neutral" };
    case "preempted": return { label: "Switching computers", tone: "running" };
    case "ready": return { label: "Ready", tone: "done" };
    case "failed": return { label: "Didn't finish", tone: "error" };
    case "cancelled": return { label: "Stopped", tone: "neutral" };
    default: return { label: STEPS.find((s) => s.phase === status)?.label ?? "Running", tone: "running" };
  }
}

/** File size in plain units, e.g. "1.9 GB". */
export function fileSize(bytes: number, num: Num = String): string {
  const units = ["bytes", "KB", "MB", "GB", "TB"];
  let v = bytes;
  let u = 0;
  while (v >= 1024 && u < units.length - 1) { v /= 1024; u++; }
  return `${num(u === 0 ? String(v) : v.toFixed(1))} ${units[u]}`;
}
