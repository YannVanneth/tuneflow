"use client";
// The small pill at the bottom of the canvas: "N things to fix" opens the list (each item selects and centres its
// step, most have "Fix it for me"); with nothing to fix it says everything is ready; while checking it says so.

import { IconAlertTriangleFilled, IconChevronUp, IconCircleCheckFilled, IconX } from "@tabler/icons-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef } from "react";
import { IconButton } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { CheckResult, Problem } from "@/lib/workflow-types";
import { ProblemList } from "./problem-list";

export function ProblemsPill({ check, open, onOpenChange, readOnly, onFix, onShow, stepName }: {
  check: CheckResult | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  readOnly?: boolean;
  onFix: (p: Problem) => void;
  /** Select and centre the step a problem is about. */
  onShow: (nodeId: string) => void;
  stepName: (id: string) => string | null;
}) {
  const { t, num } = useI18n();
  const still = useReducedMotion();
  const box = useRef<HTMLDivElement>(null);
  const problems = check?.problems ?? [];

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) onOpenChange(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") onOpenChange(false); };
    document.addEventListener("pointerdown", away, true);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", key); };
  }, [open, onOpenChange]);

  const pill = "inline-flex h-9 items-center gap-2 rounded-full border bg-white/95 px-3.5 text-[13px] font-semibold shadow-md shadow-brand-900/10 backdrop-blur";

  if (check === null) {
    return (
      <span role="status" className={cn(pill, "border-neutral-200 text-neutral-600")}>
        <span className="size-2 animate-shimmer rounded-full bg-sky-500" aria-hidden />
        {t("Working out the details…")}
      </span>
    );
  }
  if (problems.length === 0) {
    return (
      <span role="status" className={cn(pill, "border-emerald-200 text-emerald-800")}>
        <IconCircleCheckFilled className="size-4 text-emerald-500" aria-hidden />
        {t("Everything is ready")}
      </span>
    );
  }
  const title = problems.length === 1 ? t("1 thing to fix") : t("{n} things to fix", { n: num(problems.length) });
  return (
    <div ref={box} className="relative flex flex-col items-center">
      <AnimatePresence>
        {open && (
          <motion.div role="dialog" aria-label={t("Things to fix")}
            initial={still ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 6 }}
            className="scroll-thin absolute bottom-12 flex max-h-[min(60vh,460px)] w-[min(420px,calc(100vw-32px))] flex-col gap-3 overflow-y-auto rounded-2xl border border-neutral-200 bg-white p-4 shadow-2xl shadow-brand-900/15">
            <div className="flex items-start justify-between gap-3">
              <div className="flex flex-col gap-0.5">
                <h2 className="text-sm font-semibold text-neutral-900">{title}</h2>
                <p className="text-xs text-neutral-500">{t("Fix these before you start. Most can be fixed for you.")}</p>
              </div>
              <IconButton label={t("Close")} onClick={() => onOpenChange(false)}><IconX /></IconButton>
            </div>
            <ProblemList problems={problems} onFix={onFix} onOpen={(id) => { onShow(id); }} stepName={stepName} readOnly={readOnly} />
          </motion.div>
        )}
      </AnimatePresence>
      <button type="button" aria-expanded={open} onClick={() => onOpenChange(!open)}
        className={cn(pill, "border-amber-300 text-amber-900 hover:bg-amber-50")}>
        <IconAlertTriangleFilled className="size-4 text-amber-500" aria-hidden />
        {title}
        <IconChevronUp className={cn("size-4 transition-transform", !open && "rotate-180")} aria-hidden />
      </button>
    </div>
  );
}
