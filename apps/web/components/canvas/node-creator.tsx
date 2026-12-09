"use client";
// "Add a step": a panel that slides in on the right of the canvas (the whole screen on a phone) with a search box
// and every kind of step, grouped, each with its icon and one line of help. A step the project can have only one of,
// and already has, is greyed out with the reason. Picking one adds it after the step whose "+" was pressed.

import { IconSearch, IconX } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { IconButton } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Category, Graph, NodeType, NodeTypeId } from "@/lib/workflow-types";
import { CATEGORY_TINT, StepIcon } from "./step-node";

const CATEGORY_NAME: Record<Category, string> = {
  data: "Training data",
  brain: "Brain",
  teach: "Teaching",
  compute: "Budget & computer",
  check: "Quality",
  save: "Saving",
};

export function NodeCreator({ nodeTypes, graph, afterLabel, onPick, onClose, fullScreen }: {
  nodeTypes: NodeType[];
  graph: Graph;
  /** The name of the step the new one goes after, or null for "after the last step". */
  afterLabel: string | null;
  onPick: (type: NodeTypeId) => void;
  onClose: () => void;
  fullScreen?: boolean;
}) {
  const { t } = useI18n();
  const still = useReducedMotion();
  const [query, setQuery] = useState("");
  const search = useRef<HTMLInputElement>(null);

  useEffect(() => { search.current?.focus({ preventScroll: true }); }, []);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [onClose]);

  const q = query.trim().toLowerCase();
  const matches = (nt: NodeType) => !q || [nt.label, nt.help, CATEGORY_NAME[nt.category]]
    .some((s) => s.toLowerCase().includes(q) || t(s).toLowerCase().includes(q));
  const count = (type: NodeTypeId) => graph.nodes.filter((n) => n.type === type).length;
  const full = (nt: NodeType) => count(nt.type) >= nt.max_count;

  const groups: [Category, NodeType[]][] = [];
  for (const nt of [...nodeTypes].sort((a, b) => a.order - b.order).filter(matches)) {
    const g = groups.find(([c]) => c === nt.category);
    if (g) g[1].push(nt); else groups.push([nt.category, [nt]]);
  }
  const first = groups.flatMap(([, types]) => types).find((nt) => !full(nt));

  return (
    <motion.div role="dialog" aria-label={t("Add a step")}
      initial={still ? false : { opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 24 }}
      className={cn("z-30 flex flex-col bg-white",
        fullScreen ? "fixed inset-0" : "absolute top-0 right-0 bottom-0 w-[360px] border-l border-neutral-200 shadow-2xl shadow-brand-900/10")}>
      <header className="flex items-start gap-3 border-b border-neutral-200 px-4 pt-4 pb-3">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h2 className="text-base font-semibold text-neutral-900">{t("Add a step")}</h2>
          <p className="truncate text-xs text-neutral-500">
            {afterLabel ? t("It goes after {step}.", { step: afterLabel }) : t("It goes after the last step.")}
          </p>
        </div>
        <IconButton label={t("Close")} onClick={onClose}><IconX /></IconButton>
      </header>
      <div className="border-b border-neutral-200 px-4 py-3">
        <label className="relative flex items-center">
          <IconSearch className="pointer-events-none absolute left-3 size-4 text-neutral-400" aria-hidden />
          <input ref={search} type="search" value={query} onChange={(e) => setQuery(e.target.value)}
            aria-label={t("Search steps")} placeholder={t("Search steps")}
            onKeyDown={(e) => { if (e.key === "Enter" && first) { e.preventDefault(); onPick(first.type); } }}
            className="h-10 w-full rounded-lg border border-neutral-200 bg-white pr-3 pl-9 text-sm outline-none transition placeholder:text-neutral-400 focus:border-brand-500 focus:ring-4 focus:ring-brand-500/15" />
        </label>
      </div>
      <div className="scroll-thin flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-3 py-3">
        {groups.length === 0 && <p className="px-2 py-6 text-center text-sm text-neutral-500">{t("No step matches that.")}</p>}
        {groups.map(([cat, types]) => (
          <section key={cat} className="flex flex-col gap-1">
            <h3 className="px-2 text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t(CATEGORY_NAME[cat])}</h3>
            {types.map((nt) => {
              const off = full(nt);
              return (
                <button key={nt.type} type="button" disabled={off} onClick={() => onPick(nt.type)}
                  className="flex items-start gap-3 rounded-xl px-2 py-2.5 text-left transition hover:bg-brand-50/70 disabled:cursor-default disabled:opacity-55 disabled:hover:bg-transparent">
                  <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl ring-1 [&_svg]:size-5", CATEGORY_TINT[nt.category])}>
                    <StepIcon name={nt.icon} />
                  </span>
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-sm font-semibold text-neutral-900">{t(nt.label)}</span>
                    <span className="text-xs leading-snug text-neutral-500">
                      {off ? t("Already on your canvas. A project needs only one.") : t(nt.help)}
                    </span>
                  </span>
                </button>
              );
            })}
          </section>
        ))}
      </div>
    </motion.div>
  );
}
