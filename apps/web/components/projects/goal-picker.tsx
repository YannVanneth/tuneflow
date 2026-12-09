"use client";

// "What do you want your AI to do?": one card per template, picked like a radio button.

import { IconCheck } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import { useRef } from "react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Template, TemplateId } from "@/lib/workflow-types";
import { GoalIcon } from "./goal-icon";

export function GoalPicker({ templates, value, onChange }: {
  templates: Template[]; value: TemplateId | null; onChange: (t: Template) => void;
}) {
  const { t } = useI18n();
  const still = useReducedMotion();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const current = Math.max(0, templates.findIndex((x) => x.id === value));

  const onKey = (e: React.KeyboardEvent, i: number) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = (i + step + templates.length) % templates.length;
    refs.current[next]?.focus();
    onChange(templates[next]);
  };

  return (
    <div role="radiogroup" aria-label={t("What do you want your AI to do?")} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {templates.map((tpl, i) => {
        const on = tpl.id === value;
        return (
          <motion.button key={tpl.id} ref={(el) => { refs.current[i] = el; }} type="button" role="radio" aria-checked={on}
            tabIndex={i === current ? 0 : -1} onClick={() => onChange(tpl)} onKeyDown={(e) => onKey(e, i)}
            initial={still ? false : { opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.3, delay: i * 0.06 }}
            className={cn(
              "relative flex flex-col gap-3 rounded-2xl border bg-white p-4 text-left shadow-sm transition-colors outline-none focus-visible:ring-4 focus-visible:ring-brand-500/20",
              on ? "border-brand-500 ring-1 ring-brand-500" : "border-neutral-200 hover:border-brand-300 hover:bg-brand-50/40",
            )}>
            <span className={cn("grid size-11 place-items-center rounded-xl", on ? "bg-brand-600 text-white" : "bg-brand-500/10 text-brand-600")}>
              <GoalIcon name={tpl.icon} />
            </span>
            <span className="flex flex-col gap-1">
              <span className="text-[15px] font-semibold text-neutral-900">{t(tpl.label)}</span>
              <span className="text-[13px] leading-relaxed text-neutral-500">{t(tpl.hint)}</span>
            </span>
            {on && (
              <span className="absolute top-3 right-3 grid size-6 place-items-center rounded-full bg-brand-600 text-white">
                <IconCheck size={14} />
              </span>
            )}
          </motion.button>
        );
      })}
    </div>
  );
}
