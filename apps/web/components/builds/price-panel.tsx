"use client";

// The price, before anything is spent: how many examples, from how many pages, about what it costs, how long it
// takes and the budget left. A slider picks how many examples (50 to 2000); plain reasons show as chips; a warning
// shows (and Make examples waits) when the price doesn't fit the monthly budget.

import { IconAlertTriangle, IconChevronDown, IconCoin, IconSparkles } from "@tabler/icons-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { Button, Spinner } from "@/components/kit";
import { money } from "@/components/runs/format";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { GenEstimate } from "@/lib/builds-types";
import { count, minutesInWords } from "./format";
import { Rich } from "./rich";

export const MIN_EXAMPLES = 50;
export const MAX_EXAMPLES = 2000;

export function PricePanel({ estimate, estimating, error, target, onTarget, onMake, waiting }: {
  estimate: GenEstimate | null; estimating: boolean; error: string | null;
  /** The number on the slider, once the person has moved it; null = the suggested amount. */
  target: number | null; onTarget: (n: number) => void; onMake: () => void;
  /** A normal step still to do first (e.g. files still being read), in plain words. */
  waiting?: string | null;
}) {
  const { t, num } = useI18n();
  const [details, setDetails] = useState(false);
  const usd = (n: number) => money(n, num);
  const e = error ? null : estimate;
  const shown = target ?? e?.n_examples ?? 600;
  const fill = ((Math.min(MAX_EXAMPLES, Math.max(MIN_EXAMPLES, shown)) - MIN_EXAMPLES) / (MAX_EXAMPLES - MIN_EXAMPLES)) * 100;
  const overBudget = !!e && !e.fits_monthly_budget;
  const blocked = !e || overBudget || !!waiting || estimating;
  const b = (s: React.ReactNode) => <strong className="font-bold text-neutral-900 tabular-nums">{s}</strong>;

  return (
    <div data-testid="build-price" className="flex flex-col gap-4">
      <div className="flex items-start gap-3.5">
        <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-500/10 text-brand-600">
          {estimating ? <Spinner /> : <IconCoin size={22} />}
        </div>
        <div className="flex min-w-0 flex-col gap-1">
          {e ? (
            <>
              <p className="text-[15px] leading-snug text-neutral-700">
                {e.n_pages === 1
                  ? <Rich text={t("We'll create about {n} examples from 1 page")} parts={{ n: b(count(e.n_examples, num)) }} />
                  : e.n_pages > 0
                  ? <Rich text={t("We'll create about {n} examples from {pages} pages")} parts={{ n: b(count(e.n_examples, num)), pages: b(count(e.n_pages, num)) }} />
                  : <Rich text={t("We'll create about {n} examples from your files")} parts={{ n: b(count(e.n_examples, num)) }} />}
              </p>
              <p className="flex flex-wrap items-baseline gap-x-2 text-sm text-neutral-500">
                <span className="text-2xl font-bold tracking-tight text-neutral-900 tabular-nums">{t("about {usd}", { usd: usd(e.usd) })}</span>
                {" "}<span aria-hidden>·</span>{" "}
                <span>{minutesInWords(e.minutes, t, num)}</span>
                {" "}<span aria-hidden>·</span>{" "}
                <span>{t("Your remaining budget")} <span className="font-semibold text-neutral-700 tabular-nums">{usd(e.remaining_budget_usd)}</span></span>
              </p>
            </>
          ) : (
            <p className="py-2 text-sm text-neutral-500">{waiting ?? (error ? t("The price can't be worked out yet.") : t("Working out the price…"))}</p>
          )}
        </div>
      </div>

      <div className={cn("flex flex-col gap-2 rounded-xl border border-neutral-200 bg-neutral-50/70 px-4 py-3", !e && "opacity-60")}>
        <div className="flex items-baseline justify-between gap-3">
          <label htmlFor="build-target" className="text-[13px] font-semibold text-neutral-700">{t("How many examples")}</label>
          <span className="text-sm font-semibold text-brand-700 tabular-nums">{t("about {n}", { n: count(shown, num) })}</span>
        </div>
        <input id="build-target" type="range" min={MIN_EXAMPLES} max={MAX_EXAMPLES} step={50} value={shown} disabled={!e && !error}
          onChange={(ev) => onTarget(Number(ev.target.value))}
          style={{ background: `linear-gradient(to right, var(--color-brand-500) ${fill}%, var(--color-brand-100) ${fill}%)` }}
          className="h-2 w-full cursor-pointer appearance-none rounded-full outline-none disabled:cursor-not-allowed
            focus-visible:ring-4 focus-visible:ring-brand-500/20
            [&::-webkit-slider-thumb]:size-5 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-brand-600 [&::-webkit-slider-thumb]:bg-white [&::-webkit-slider-thumb]:shadow-md [&::-webkit-slider-thumb]:shadow-brand-900/20
            [&::-moz-range-thumb]:size-5 [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-2 [&::-moz-range-thumb]:border-brand-600 [&::-moz-range-thumb]:bg-white" />
        <div className="flex justify-between text-[11px] text-neutral-500 tabular-nums">
          <span>{t("Fewer, cheaper")}</span><span>{t("More, better coverage")}</span>
        </div>
      </div>

      {error && (
        <p role="alert" className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-50 px-3 py-2 text-[13px] text-amber-800">
          <IconAlertTriangle size={16} className="mt-0.5 shrink-0" />{t(error)}
        </p>
      )}
      {overBudget && (
        <p role="alert" className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-50 px-3 py-2 text-[13px] text-amber-800">
          <IconAlertTriangle size={16} className="mt-0.5 shrink-0" />
          {t("This could cost up to {high}, more than the {left} left in your monthly budget. Try fewer examples, or ask your admin to raise your budget.",
            { high: usd(e.usd_high), left: usd(e.remaining_budget_usd) })}
        </p>
      )}

      {e && (
        <div className="flex flex-wrap items-center gap-1.5">
          {e.explanations.map((x) => (
            <span key={x} className="rounded-full border border-brand-200 bg-brand-50 px-2.5 py-1 text-[11px] text-brand-800">{t(x)}</span>
          ))}
          <button type="button" onClick={() => setDetails((d) => !d)} aria-expanded={details}
            className="ml-auto inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] font-semibold text-neutral-500 hover:bg-neutral-100 hover:text-neutral-800">
            {details ? t("Hide technical details") : t("Show technical details")}
            <IconChevronDown size={13} className={cn("transition-transform", details && "rotate-180")} />
          </button>
        </div>
      )}
      <AnimatePresence initial={false}>
        {e && details && (
          <motion.dl initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            className="grid grid-cols-2 gap-x-6 gap-y-1 overflow-hidden rounded-lg bg-neutral-50 px-3 py-2 font-mono text-[11px] text-neutral-600 sm:grid-cols-3">
            <Detail k={t("AI model")} v={e.model} />
            <Detail k={t("Worst case")} v={usd(e.usd_high)} />
            <Detail k={t("Minutes")} v={num(e.minutes.toFixed(1))} />
          </motion.dl>
        )}
      </AnimatePresence>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-4">
        <p className="max-w-md text-xs text-neutral-500">
          {t("You only pay for what is made. It stops before going over your budget.")}
        </p>
        <Button variant="primary" size="lg" disabled={blocked} onClick={onMake} className="w-full sm:w-auto">
          <IconSparkles />
          {e ? t("Make examples ({usd})", { usd: usd(e.usd) }) : t("Make examples")}
        </Button>
      </div>
    </div>
  );
}

function Detail({ k, v }: { k: string; v: string }) {
  return <div className="flex flex-col py-1"><dt className="text-neutral-400">{k}</dt><dd className="font-semibold text-neutral-800">{v}</dd></div>;
}
