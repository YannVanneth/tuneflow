"use client";

// The price, always in view: a short bar stuck to the bottom of the new-training page with the estimate in dollars,
// how long it takes, the budget left, any limit that doesn't fit, and the Start button. The plain reasons
// (Autopilot's choices, then the machine's) wait behind "Show technical details", so the bar stays small.

import { IconAlertTriangle, IconChevronDown, IconCoin, IconPlayerPlayFilled } from "@tabler/icons-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { Badge, Button, Spinner } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { type CostState, formatDuration, formatUsd, startBlocker } from "./cost";

export function CostBar({ onStart, ...state }: CostState & { onStart: () => void }) {
  const { t, num } = useI18n();
  const [details, setDetails] = useState(false);
  const usd = (n: number) => formatUsd(n, num);
  const blocker = startBlocker(state, t, num);
  const e = state.fileReady && !state.error ? state.estimate : null;

  return (
    <div data-testid="cost-bar" className="sticky bottom-3 z-30 max-h-[70vh] overflow-y-auto rounded-2xl border border-brand-200 bg-white/95 p-px shadow-xl shadow-brand-900/10 backdrop-blur">
      <div className="flex flex-col gap-2.5 rounded-[15px] p-3 sm:p-4">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <div className="hidden size-11 shrink-0 place-items-center rounded-xl bg-brand-500/10 text-brand-600 sm:grid">
              {state.estimating ? <Spinner /> : <IconCoin size={22} />}
            </div>
            <div className="flex min-w-0 flex-col">
              <p className="flex flex-wrap items-baseline gap-x-2 text-sm text-neutral-500">
                <span className="font-semibold text-neutral-700">{t("Estimated")}</span>{" "}
                <span className={cn("text-2xl font-bold tracking-tight text-neutral-900 tabular-nums", !e && "text-neutral-300")}>
                  {e ? usd(e.usd) : "$—"}
                </span>
                {e && <><span aria-hidden>·</span><span>{formatDuration(e.hours, t, num)}</span></>}
                {e?.interruptible && e.savings_usd != null && e.savings_usd > 0 && (
                  <Badge tone="done">{t("Saves about {usd}", { usd: usd(e.savings_usd) })}</Badge>
                )}
              </p>
              {e && (
                <p className="text-xs text-neutral-500">
                  {t("Your remaining budget")} <span className="font-semibold text-neutral-700 tabular-nums">{usd(e.remaining_budget_usd)}</span>
                </p>
              )}
            </div>
          </div>
          <Button variant="primary" size="lg" disabled={!!blocker || state.estimating} onClick={onStart} className="w-full sm:w-auto">
            <IconPlayerPlayFilled />
            {e ? t("Start training ({usd})", { usd: usd(e.usd) }) : t("Start training")}
          </Button>
        </div>

        {blocker && (
          blocker.kind === "warn"
            ? <p role="alert" className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-50 px-3 py-2 text-[13px] text-amber-800">
                <IconAlertTriangle size={16} className="mt-0.5 shrink-0" />{blocker.message}
              </p>
            : <p className="text-xs text-neutral-500">{blocker.message}</p>
        )}

        {e && (
          <div className="flex justify-end">
            <button type="button" onClick={() => setDetails((d) => !d)} aria-expanded={details}
              className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] font-semibold text-neutral-500 hover:bg-neutral-100 hover:text-neutral-800">
              {details ? t("Hide technical details") : t("Show technical details")}
              <IconChevronDown size={13} className={cn("transition-transform", details && "rotate-180")} />
            </button>
          </div>
        )}
        <AnimatePresence initial={false}>
          {e && details && (
            <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
              className="flex flex-col gap-2 overflow-hidden">
              <ul className="flex flex-wrap gap-1.5">
                {[...(e.decision?.explanations ?? []), ...(e.decision?.stepped_down ?? []), ...e.explanations].map((x) => (
                  <li key={x} className="rounded-full border border-brand-200 bg-brand-50 px-2.5 py-1 text-[11px] text-brand-800">{t(x)}</li>
                ))}
              </ul>
              <dl className="grid grid-cols-2 gap-x-6 gap-y-1 rounded-lg bg-neutral-50 px-3 py-2 font-mono text-[11px] text-neutral-600 sm:grid-cols-4">
                <Detail k={t("GPU")} v={e.gpu_name} />
                <Detail k={t("Price per hour")} v={usd(e.dph_usd)} />
                <Detail k={t("Hours")} v={num(e.hours.toFixed(2))} />
                <Detail k={t("Worst case")} v={usd(e.usd_high)} />
              </dl>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}

function Detail({ k, v }: { k: string; v: string }) {
  return <div className="flex flex-col py-1"><dt className="text-neutral-400">{k}</dt><dd className="font-semibold text-neutral-800">{v}</dd></div>;
}
