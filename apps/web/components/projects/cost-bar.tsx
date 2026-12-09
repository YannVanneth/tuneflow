"use client";

// The price of a project, on the right of the project's top bar: "about $0.80 · 45 min · $18.20 left" (the reasons
// and the details open from it) and Start with the most it can cost. While a check runs it says so calmly; when the
// check fails editing goes on and a Retry waits here; problems turn Start off and point at the first one.

import { IconAlertTriangle, IconChevronDown, IconPlayerPlayFilled, IconRefresh } from "@tabler/icons-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Button, Spinner } from "@/components/kit";
import { formatUsd } from "@/components/new-run/cost";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { CheckResult, Problem } from "@/lib/workflow-types";

export interface CostBarProps {
  /** The newest check of the graph on screen; null before the first one answers. */
  check: CheckResult | null;
  checking: boolean;
  /** Why the newest check failed, or null. */
  error: string | null;
  onRetry: () => void;
  onStart: () => void;
  onShowProblem: (p: Problem) => void;
  className?: string;
}

/** True when Start may be pressed: a fresh, successful check with a price and nothing to fix. */
export function canStart({ check, checking, error }: Pick<CostBarProps, "check" | "checking" | "error">): boolean {
  return !checking && !error && !!check?.can_start && !!check.estimate && check.problems.length === 0;
}

/** Every plain reason behind the price, once each. */
export function reasonsOf(check: CheckResult): string[] {
  const all = [...(check.decision?.explanations ?? []), ...(check.estimate?.explanations ?? [])];
  return [...new Set(all)];
}

type T = (en: string, v?: Record<string, string | number>) => string;

/** "45 min", "1 hr 30 min": rounded to 5 minutes, never less than 5. */
export function shortDuration(hours: number, t: T, num: (s: string) => string): string {
  const mins = Math.max(5, Math.round((hours * 60) / 5) * 5);
  const h = Math.floor(mins / 60), m = mins % 60;
  if (h === 0) return t("{m} min", { m: num(String(m)) });
  if (m === 0) return t("{h} hr", { h: num(String(h)) });
  return t("{h} hr {m} min", { h: num(String(h)), m: num(String(m)) });
}

export function CostBar({ check, checking, error, onRetry, onStart, onShowProblem, className }: CostBarProps) {
  const { t, num } = useI18n();
  const [details, setDetails] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!details) return;
    const away = (ev: PointerEvent) => { if (!box.current?.contains(ev.target as Node)) setDetails(false); };
    const key = (ev: KeyboardEvent) => { if (ev.key === "Escape") setDetails(false); };
    document.addEventListener("pointerdown", away, true);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", key); };
  }, [details]);
  const usd = (n: number) => formatUsd(n, num);
  const e = check?.estimate ?? null;
  const problems = check?.problems ?? [];
  const failed = !!error && !checking;
  const stepped = check?.decision?.stepped_down ?? [];

  return (
    <div data-testid="cost-bar" className={cn("flex min-w-0 flex-wrap items-center justify-end gap-2", className)}>
      {failed ? (
        <span role="alert" title={t("You can keep editing.")}
          className="inline-flex h-9 items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-50 pr-1 pl-2.5 text-[13px] font-medium text-amber-800">
          <IconAlertTriangle size={16} className="shrink-0" />
          <span className="truncate">{t("Couldn't check the price right now")}</span>
          <Button size="sm" variant="ghost" onClick={onRetry} className="h-7 text-amber-900 hover:bg-amber-100"><IconRefresh />{t("Retry")}</Button>
        </span>
      ) : problems.length > 0 ? (
        <button type="button" onClick={() => onShowProblem(problems[0])}
          className="inline-flex h-9 items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-50 px-3 text-[13px] font-semibold text-amber-800 transition hover:bg-amber-100">
          <IconAlertTriangle size={16} className="shrink-0" />
          {problems.length === 1 ? t("Fix 1 thing before starting") : t("Fix {n} things before starting", { n: num(problems.length) })}
        </button>
      ) : null}

      {checking && !e && (
        <span role="status" className="inline-flex h-9 items-center gap-2 px-2 text-[13px] text-neutral-500">
          <Spinner className="size-3.5 text-brand-600" />{t("Working out the price…")}
        </span>
      )}
      {e && (
        <div ref={box} className="relative">
          <button type="button" aria-expanded={details} aria-haspopup="dialog" onClick={() => setDetails((d) => !d)}
            className={cn("inline-flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-[13px] text-neutral-600 tabular-nums transition hover:bg-neutral-100",
              checking && "opacity-60")}>
            {checking && <Spinner className="size-3.5 text-brand-600" />}
            {checking && <span className="sr-only" role="status">{t("Working out the price…")}</span>}
            <span>
              <strong className="font-semibold text-neutral-900">{t("about {usd}", { usd: usd(e.usd) })}</strong>
              {` · ${shortDuration(e.hours, t, num)} · ${t("{usd} left", { usd: usd(e.remaining_budget_usd) })}`}
            </span>
            <IconChevronDown size={14} className={cn("shrink-0 text-neutral-400 transition-transform", details && "rotate-180")} />
          </button>
          <AnimatePresence>
            {details && (
          <motion.div role="dialog" aria-label={t("Price details")} initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="absolute top-11 right-0 z-50 flex w-[min(380px,calc(100vw-24px))] flex-col gap-3 rounded-xl border border-neutral-200 bg-white p-4 shadow-2xl shadow-brand-900/15">
              <h2 className="text-sm font-semibold text-neutral-900">{t("Price details")}</h2>
              <ul className="flex flex-col gap-1 text-[13px] text-neutral-700">
                {check && reasonsOf(check).map((x) => <li key={x} className="flex gap-2"><span aria-hidden className="text-brand-500">•</span>{t(x)}</li>)}
              </ul>
              {stepped.length > 0 && (
                <div className="flex flex-col gap-1">
                  <p className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t("Changed to fit your budget")}</p>
                  <ul className="flex flex-col gap-1 text-[13px] text-neutral-700">
                    {stepped.map((x) => <li key={x} className="flex gap-2"><span aria-hidden className="text-accent-500">•</span>{t(x)}</li>)}
                  </ul>
                </div>
              )}
              <dl className="grid grid-cols-2 gap-x-6 gap-y-1 rounded-lg bg-neutral-50 px-3 py-2 text-[11px] text-neutral-600">
                <Detail k={t("Computer")} v={e.gpu_name} />
                <Detail k={t("Price per hour")} v={usd(e.dph_usd)} />
                <Detail k={t("Most likely")} v={usd(e.usd)} />
                <Detail k={t("At most")} v={t("at most {usd}", { usd: usd(e.usd_high) })} />
                <Detail k={t("Your remaining budget:")} v={usd(e.remaining_budget_usd)} />
              </dl>
          </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}

      <Button variant="primary" disabled={!canStart({ check, checking, error })} onClick={onStart}>
        <IconPlayerPlayFilled />
        {e ? t("Start training (at most {usd})", { usd: usd(e.usd_high) }) : t("Start training")}
      </Button>
    </div>
  );
}

function Detail({ k, v }: { k: string; v: string }) {
  return <div className="flex flex-col py-1"><dt className="text-neutral-400">{k}</dt><dd className="font-semibold text-neutral-800">{v}</dd></div>;
}
