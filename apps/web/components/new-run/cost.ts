// Plain-words money and time for the new-training page, and the one reason (if any) the Start button must wait.

import type { Estimate } from "@/lib/runs-types";

type T = (en: string, vars?: Record<string, string | number | null | undefined>) => string;
const same = (s: string) => s;
const plain: T = (en, vars) => en.replace(/\{(\w+)\}/g, (m, k: string) => (vars && k in vars ? String(vars[k] ?? "") : m));

/** Dollars with two decimals, e.g. "$0.32". `num` turns the digits Khmer in km. */
export function formatUsd(n: number, num: (s: string) => string = same): string {
  return `$${num((Math.round(n * 100) / 100).toFixed(2))}`;
}

/** "about 45 min", "about 1 hr 30 min": rounded to 5 minutes, never less than 5. */
export function formatDuration(hours: number, t: T = plain, num: (s: string) => string = same): string {
  const mins = Math.max(5, Math.round((hours * 60) / 5) * 5);
  const h = Math.floor(mins / 60), m = mins % 60;
  if (h === 0) return t("about {m} min", { m: num(String(m)) });
  if (m === 0) return t("about {h} hr", { h: num(String(h)) });
  return t("about {h} hr {m} min", { h: num(String(h)), m: num(String(m)) });
}

/** A limit with room to spare: the worst case plus a quarter, rounded up to the next 50 cents. A run that reaches
 *  its limit stops at once, even while saving the result, so the limit must not sit exactly on the worst case. */
export function suggestedLimit(usdHigh: number): number {
  return Math.ceil((usdHigh * 1.25 - 1e-9) / 0.5) * 0.5;
}

export type CostState = {
  estimate: Estimate | null;
  estimating: boolean;
  error: string | null;
  /** The most this run may spend, as typed; null when blank or not a number. */
  maxSpend: number | null;
  fileReady: boolean;
  /** Something else on the form to fix first, in plain words (e.g. a badly written Hugging Face name). */
  problem?: string | null;
  /** Something else still to fill in (a normal step, not a mistake), e.g. where to save the result. */
  pending?: string | null;
};

/** Why Start can't be pressed yet. `wait` is a normal step still to do; `warn` is a money limit that doesn't fit. */
export type Blocker = { kind: "wait" | "warn"; message: string };

export function startBlocker(s: CostState, t: T = plain, num: (s: string) => string = same): Blocker | null {
  const usd = (n: number) => formatUsd(n, num);
  if (!s.fileReady) return { kind: "wait", message: t("Add your training file to see the price.") };
  if (s.error) return { kind: "warn", message: s.error };
  if (!s.estimate) return { kind: "wait", message: t("Working out the price…") };
  const e = s.estimate;
  if (!e.fits_monthly_budget) {
    return { kind: "warn", message: t("This could cost up to {high}, more than the {left} left in your monthly budget. Try a smaller brain or a quicker setting, or ask your admin to raise your budget.", { high: usd(e.usd_high), left: usd(e.remaining_budget_usd) }) };
  }
  if (!e.fits_run_cap) {
    return { kind: "warn", message: t("This could cost up to {high}, more than your team allows for one training. Try a smaller brain or a quicker setting, or ask your admin.", { high: usd(e.usd_high) }) };
  }
  if (s.maxSpend == null) return { kind: "warn", message: t("Enter the most this training may spend, in dollars.") };
  if (e.usd_high > s.maxSpend) {
    return { kind: "warn", message: t("This could cost up to {high}, more than your {cap} limit. Set the limit to {suggest} or more, or try a smaller brain or a quicker setting. The limit should leave room for saving your AI at the end.", { high: usd(e.usd_high), cap: usd(s.maxSpend), suggest: usd(suggestedLimit(e.usd_high)) }) };
  }
  if (s.problem) return { kind: "warn", message: s.problem };
  if (s.pending) return { kind: "wait", message: s.pending };
  return null;
}
