"use client";

// Where the run is, as a calm list of friendly steps. The current step glides into place and breathes softly.

import { IconCheck, IconPlayerStopFilled, IconX } from "@tabler/icons-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { RunPhase } from "@/lib/runs-types";
import { phaseSteps, type StepState } from "./format";

function Marker({ state, n }: { state: StepState; n: number }) {
  const { num } = useI18n();
  const still = useReducedMotion();
  if (state === "done") {
    return (
      <motion.span initial={still ? false : { scale: 0.6 }} animate={{ scale: 1 }}
        className="grid size-7 place-items-center rounded-full bg-emerald-500 text-white shadow-sm shadow-emerald-900/20 [&_svg]:size-4">
        <IconCheck stroke={3} />
      </motion.span>
    );
  }
  if (state === "failed" || state === "stopped") {
    return (
      <span className={cn("grid size-7 place-items-center rounded-full text-white [&_svg]:size-3.5",
        state === "failed" ? "bg-red-500" : "bg-neutral-400")}>
        {state === "failed" ? <IconX stroke={3} /> : <IconPlayerStopFilled />}
      </span>
    );
  }
  if (state === "current") {
    return (
      <span className="relative grid size-7 place-items-center">
        {!still && (
          <motion.span aria-hidden className="absolute inset-0 rounded-full bg-sky-400/40"
            animate={{ scale: [1, 1.7], opacity: [0.6, 0] }} transition={{ duration: 1.8, repeat: Infinity, ease: "easeOut" }} />
        )}
        <span className="relative grid size-7 place-items-center rounded-full border-2 border-sky-500 bg-white">
          <motion.span className="size-2.5 rounded-full bg-sky-500"
            animate={still ? undefined : { scale: [1, 0.7, 1] }} transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }} />
        </span>
      </span>
    );
  }
  return (
    <span className="grid size-7 place-items-center rounded-full border border-neutral-200 bg-white text-[11px] font-semibold text-neutral-400 tabular-nums">
      {num(n)}
    </span>
  );
}

export function PhaseTimeline({ status, stage, className }: { status: RunPhase; stage: string | null; className?: string }) {
  const { t } = useI18n();
  const still = useReducedMotion();
  const steps = phaseSteps(status, stage);
  return (
    <ol className={cn("relative flex flex-col", className)}>
      {steps.map((s, i) => {
        const last = i === steps.length - 1;
        const active = s.state === "current" || s.state === "failed" || s.state === "stopped";
        return (
          <li key={s.phase} data-state={s.state} aria-current={s.state === "current" ? "step" : undefined}
            className="relative flex gap-3 pb-1">
            {!last && (
              <span aria-hidden className="absolute top-[34px] -bottom-1.5 left-[13px] w-0.5 overflow-hidden rounded-full bg-neutral-200">
                <motion.span className="block w-full bg-emerald-400" initial={false}
                  animate={{ height: s.state === "done" ? "100%" : "0%" }} transition={{ duration: still ? 0 : 0.6, ease: "easeOut" }} />
              </span>
            )}
            <div className="relative z-10 shrink-0 pt-1.5"><Marker state={s.state} n={i + 1} /></div>
            <div className="relative min-w-0 flex-1 rounded-xl px-3 py-2">
              {active && (
                <motion.div layoutId="run-current-step" aria-hidden transition={{ type: "spring", stiffness: 260, damping: 30 }}
                  className={cn("absolute inset-0 rounded-xl ring-1",
                    s.state === "failed" ? "bg-red-50 ring-red-200" : s.state === "stopped" ? "bg-neutral-50 ring-neutral-200" : "bg-sky-50 ring-sky-200")} />
              )}
              <p className={cn("relative text-sm font-semibold",
                s.state === "upcoming" ? "text-neutral-400" : s.state === "failed" ? "text-red-700" : "text-neutral-900")}>
                {t(s.label)}
              </p>
              <AnimatePresence initial={false}>
                {s.state === "current" && (
                  <motion.p key="hint" className="relative text-xs text-neutral-500"
                    initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
                    {t(s.hint)}
                  </motion.p>
                )}
              </AnimatePresence>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
