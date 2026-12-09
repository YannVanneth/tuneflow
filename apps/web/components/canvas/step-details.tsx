"use client";
// A step opened up (double-click or Enter on it): a large panel over the canvas, the whole screen on a phone. Its
// name, icon and help on top, then what needs fixing on it with "Fix it for me". In the middle the simple settings,
// with the rest folded away under "Advanced settings"; on the left what comes into this step, on the right what comes
// out of it and what Auto chose. Escape or Close goes back to the canvas.

import { IconArrowRight, IconChevronDown, IconLogin2, IconLogout2, IconSparkles, IconTrash, IconX } from "@tabler/icons-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Button, IconButton } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { GraphNode, NodeStatus, NodeType, Problem } from "@/lib/workflow-types";
import { FieldInput } from "./field-input";
import { isAuto, valueOf } from "./graph-ops";
import { ProblemList } from "./problem-list";
import { CATEGORY_TINT, StepIcon } from "./step-node";

/** A step next to this one, as the side columns show it. */
export type Neighbour = { id: string; label: string; icon: string; category: NodeType["category"]; summary: string | null };

/** The steps Autopilot decides for: the budget step-down is shown on them. */
const DECIDED = new Set(["brain", "teach", "compute"]);

export function StepDetails({ node, nodeType, status, problems, checking, readOnly, incoming, outgoing, steppedDown,
  fullScreen, onConfig, onRemove, onFix, onClose }: {
  node: GraphNode;
  nodeType: NodeType | undefined;
  status: NodeStatus | null;
  problems: Problem[];
  checking: boolean;
  readOnly?: boolean;
  incoming: Neighbour[];
  outgoing: Neighbour[];
  /** What Autopilot changed to fit the budget (for the whole project). */
  steppedDown: string[];
  fullScreen?: boolean;
  onConfig: (patch: Record<string, unknown>) => void;
  onRemove: () => void;
  onFix: (problem: Problem) => void;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const still = useReducedMotion();
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const panel = useRef<HTMLElement>(null);
  const fields = nodeType?.fields ?? [];
  const simple = fields.filter((f) => f.group === "simple");
  const advanced = fields.filter((f) => f.group === "advanced");
  const anyAuto = fields.some((f) => isAuto(f, valueOf(node.config, f)));
  const explanations = status?.explanations ?? [];
  const fieldError = (key: string) => problems.find((p) => p.field === key && !p.fix)?.message ?? null;
  const stepProblems = problems.filter((p) => p.fix || !p.field || !fields.some((f) => f.key === p.field));
  const label = t(nodeType?.label ?? node.type);
  const stepped = DECIDED.has(node.type) ? steppedDown : [];

  useEffect(() => { panel.current?.focus({ preventScroll: true }); }, []);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && !e.defaultPrevented) onClose(); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [onClose]);

  const field = (f: (typeof fields)[number]) => (
    <FieldInput key={f.key} field={f} value={valueOf(node.config, f)} disabled={readOnly} error={fieldError(f.key)}
      onChange={(v) => onConfig({ [f.key]: v })} />
  );

  return (
    <motion.div role="dialog" aria-modal="true" aria-label={label}
      initial={still ? false : { opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
      className={cn("z-40 grid place-items-center",
        fullScreen ? "fixed inset-0 bg-white" : "absolute inset-0 bg-brand-950/25 p-4 backdrop-blur-[2px] lg:p-8")}>
      <motion.section ref={panel} tabIndex={-1} aria-label={t("Step settings")}
        initial={still ? false : { opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
        className={cn("flex w-full flex-col overflow-hidden bg-white outline-none",
          fullScreen ? "h-full" : "h-full max-h-[820px] max-w-[1180px] rounded-2xl border border-neutral-200 shadow-2xl shadow-brand-950/20")}>
        <header className="flex items-start gap-3 border-b border-neutral-200 px-5 py-4">
          <span className={cn("grid size-12 shrink-0 place-items-center rounded-2xl ring-1 [&_svg]:size-7", CATEGORY_TINT[nodeType?.category ?? "data"])}>
            <StepIcon name={nodeType?.icon ?? ""} />
          </span>
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <h2 className="text-lg font-semibold tracking-tight text-neutral-900">{label}</h2>
            {nodeType?.help && <p className="text-[13px] leading-relaxed text-neutral-500">{t(nodeType.help)}</p>}
          </div>
          <IconButton label={t("Close")} onClick={onClose}><IconX /></IconButton>
        </header>

        {stepProblems.length > 0 && (
          <div className="border-b border-red-200 bg-red-50/40 px-5 py-3">
            <ProblemList problems={stepProblems} onFix={onFix} readOnly={readOnly} />
          </div>
        )}

        <div className="scroll-thin grid min-h-0 flex-1 overflow-y-auto lg:grid-cols-[230px_minmax(0,1fr)_290px] lg:overflow-hidden">
          <aside aria-label={t("What goes in")} role="region"
            className="order-2 flex flex-col gap-3 border-t border-neutral-200 bg-neutral-50/70 px-4 py-4 lg:order-none lg:overflow-y-auto lg:border-t-0 lg:border-r">
            <SideTitle icon={<IconLogin2 />}>{t("What goes in")}</SideTitle>
            {incoming.length > 0 ? incoming.map((n) => <NeighbourCard key={n.id} n={n} />)
              : <p className="text-[13px] text-neutral-500">{t("Nothing. This is where your project starts.")}</p>}
          </aside>

          <div className="order-1 flex min-w-0 flex-col gap-6 px-5 py-5 lg:order-none lg:overflow-y-auto">
            {simple.length === 0 && advanced.length === 0 && (
              <p className="text-sm text-neutral-500">{t("This step has nothing to set. It just works.")}</p>
            )}
            {simple.map(field)}
            {advanced.length > 0 && (
              <div className="flex flex-col rounded-xl border border-neutral-200">
                <button type="button" aria-expanded={advancedOpen} onClick={() => setAdvancedOpen((o) => !o)}
                  className="flex items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-left text-[13px] font-semibold text-neutral-700 hover:bg-neutral-50">
                  <span className="flex flex-col">
                    {t("Advanced settings")}
                    <span className="text-xs font-normal text-neutral-500">{t("For people who know the technical side. Auto is fine for most.")}</span>
                  </span>
                  <IconChevronDown className={cn("size-4 shrink-0 transition-transform", advancedOpen && "rotate-180")} aria-hidden />
                </button>
                <AnimatePresence initial={false}>
                  {advancedOpen && (
                    <motion.div initial={still ? false : { height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                      <div className="flex flex-col gap-5 border-t border-neutral-200 px-3 py-4">{advanced.map(field)}</div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            )}
          </div>

          <aside className="order-3 flex flex-col gap-5 border-t border-neutral-200 bg-neutral-50/70 px-4 py-4 lg:overflow-y-auto lg:border-t-0 lg:border-l">
            <section aria-label={t("What comes out")} className="flex flex-col gap-3">
              <SideTitle icon={<IconLogout2 />}>{t("What comes out")}</SideTitle>
              {status?.summary && (
                <span className="inline-flex items-center gap-1.5 self-start rounded-full bg-brand-500/10 px-2.5 py-1 text-xs font-semibold text-brand-700">
                  <IconSparkles className="size-3.5" aria-hidden />{t(status.summary)}
                </span>
              )}
              {outgoing.length > 0 ? (
                <div className="flex flex-col gap-2">
                  <span className="text-xs text-neutral-500">{t("Then it goes on to:")}</span>
                  {outgoing.map((n) => <NeighbourCard key={n.id} n={n} arrow />)}
                </div>
              ) : <p className="text-[13px] text-neutral-500">{t("This is the last step.")}</p>}
            </section>
            <section aria-label={t("What Auto chose")} className="flex flex-col gap-2">
              <SideTitle icon={<IconSparkles />}>{t("What Auto chose")}</SideTitle>
              {explanations.length > 0 ? (
                <ul className="flex flex-col gap-1.5 text-[13px] leading-snug text-neutral-700">
                  {explanations.map((e) => <li key={e} className="flex gap-2"><span aria-hidden className="text-brand-500">•</span>{t(e)}</li>)}
                </ul>
              ) : (
                <p className={cn("text-[13px] text-neutral-600", checking && "animate-shimmer")}>
                  {checking ? t("Working out the details…")
                    : anyAuto ? t("Autopilot fills this in when it works out the price.") : t("Nothing here is left to Auto.")}
                </p>
              )}
              {stepped.length > 0 && (
                <div className="mt-1 flex flex-col gap-1 rounded-lg border border-accent-100 bg-accent-50/70 px-3 py-2">
                  <span className="text-[11px] font-bold tracking-widest text-accent-700 uppercase">{t("Changed to fit your budget")}</span>
                  <ul className="flex flex-col gap-1 text-[13px] text-neutral-700">{stepped.map((x) => <li key={x}>{t(x)}</li>)}</ul>
                </div>
              )}
            </section>
          </aside>
        </div>

        <footer className="flex items-center justify-between gap-3 border-t border-neutral-200 px-5 py-3">
          {!readOnly ? (
            <Button variant="danger" size="sm" onClick={onRemove}><IconTrash aria-hidden />{t("Remove this step")}</Button>
          ) : <span />}
          <Button variant="primary" onClick={onClose}>{t("Done")}</Button>
        </footer>
      </motion.section>
    </motion.div>
  );
}

function SideTitle({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <h3 className="flex items-center gap-1.5 text-[11px] font-bold tracking-widest text-neutral-500 uppercase [&_svg]:size-3.5">
      {icon}{children}
    </h3>
  );
}

function NeighbourCard({ n, arrow }: { n: Neighbour; arrow?: boolean }) {
  const { t } = useI18n();
  return (
    <div className="flex items-center gap-2.5 rounded-xl border border-neutral-200 bg-white px-2.5 py-2 shadow-sm">
      {arrow && <IconArrowRight className="size-3.5 shrink-0 text-neutral-400" aria-hidden />}
      <span className={cn("grid size-8 shrink-0 place-items-center rounded-lg ring-1 [&_svg]:size-4", CATEGORY_TINT[n.category])}>
        <StepIcon name={n.icon} />
      </span>
      <span className="flex min-w-0 flex-col">
        <span className="truncate text-[13px] font-semibold text-neutral-900">{n.label}</span>
        {n.summary && <span className="truncate text-[11px] text-neutral-500">{t(n.summary)}</span>}
      </span>
    </div>
  );
}
