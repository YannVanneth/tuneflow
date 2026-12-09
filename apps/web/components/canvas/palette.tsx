"use client";
// "Add a step": every kind of step, grouped, with a plain reason when one can't be added again.

import { IconPlus } from "@tabler/icons-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Category, Graph, NodeType, NodeTypeId } from "@/lib/workflow-types";
import { CATEGORY_TINT, StepIcon } from "./step-node";

const CATEGORY_NAME: Record<Category, string> = {
  data: "Training data",
  brain: "Brain",
  teach: "Teaching",
  compute: "GPU & budget",
  check: "Quality",
  save: "Saving",
};

export function Palette({ nodeTypes, graph, onAdd, className, align = "start" }: {
  nodeTypes: NodeType[]; graph: Graph; onAdd: (type: NodeTypeId) => void; className?: string; align?: "start" | "end";
}) {
  const { t } = useI18n();
  const still = useReducedMotion();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", key); };
  }, [open]);

  const sorted = [...nodeTypes].sort((a, b) => a.order - b.order);
  const groups: [Category, NodeType[]][] = [];
  for (const nt of sorted) {
    const g = groups.find(([c]) => c === nt.category);
    if (g) g[1].push(nt); else groups.push([nt.category, [nt]]);
  }
  const count = (type: NodeTypeId) => graph.nodes.filter((n) => n.type === type).length;

  return (
    <div ref={box} className={cn("relative", className)}>
      <Button variant="primary" size="sm" aria-expanded={open} aria-haspopup="dialog" onClick={() => setOpen((o) => !o)}>
        <IconPlus aria-hidden />
        {t("Add a step")}
      </Button>
      <AnimatePresence>
        {open && (
          <motion.div role="dialog" aria-label={t("Add a step")}
            initial={still ? false : { opacity: 0, y: -6, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -4 }}
            className={cn("absolute top-10 z-20 flex max-h-[min(70vh,520px)] w-80 flex-col gap-3 overflow-y-auto rounded-2xl border border-neutral-200 bg-white p-3 shadow-xl shadow-brand-900/10",
              align === "end" ? "right-0" : "left-0")}>
            {groups.map(([cat, types]) => (
              <section key={cat} className="flex flex-col gap-1">
                <h3 className="px-1 text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t(CATEGORY_NAME[cat])}</h3>
                {types.map((nt) => {
                  const full = count(nt.type) >= nt.max_count;
                  return (
                    <button key={nt.type} type="button" disabled={full}
                      onClick={() => { onAdd(nt.type); setOpen(false); }}
                      className="flex items-start gap-3 rounded-xl px-2 py-2 text-left transition hover:bg-neutral-100 disabled:cursor-default disabled:opacity-55 disabled:hover:bg-transparent">
                      <span className={cn("grid size-8 shrink-0 place-items-center rounded-lg ring-1 [&_svg]:size-4", CATEGORY_TINT[nt.category])}>
                        <StepIcon name={nt.icon} />
                      </span>
                      <span className="flex min-w-0 flex-col gap-0.5">
                        <span className="text-sm font-semibold text-neutral-900">{t(nt.label)}</span>
                        <span className="text-xs text-neutral-500">
                          {full ? t("Already on your canvas. A project needs only one.") : t(nt.help)}
                        </span>
                      </span>
                    </button>
                  );
                })}
              </section>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
