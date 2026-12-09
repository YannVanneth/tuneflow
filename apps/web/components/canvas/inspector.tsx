"use client";
// The settings of the chosen step: the simple ones first, what Autopilot chose and why, then the rest folded away
// under "Advanced settings".

import { IconChevronDown, IconSparkles, IconTrash, IconX } from "@tabler/icons-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { Button, IconButton } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { GraphNode, NodeStatus, NodeType, Problem } from "@/lib/workflow-types";
import { FieldInput } from "./field-input";
import { isAuto, valueOf } from "./graph-ops";
import { ProblemList } from "./problem-list";
import { CATEGORY_TINT, StepIcon } from "./step-node";

export function Inspector({ node, nodeType, status, problems, checking, readOnly, onConfig, onRemove, onFix, onClose }: {
  node: GraphNode;
  nodeType: NodeType | undefined;
  status: NodeStatus | null;
  problems: Problem[];
  checking: boolean;
  readOnly?: boolean;
  onConfig: (patch: Record<string, unknown>) => void;
  onRemove: () => void;
  onFix: (problem: Problem) => void;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const still = useReducedMotion();
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const fields = nodeType?.fields ?? [];
  const simple = fields.filter((f) => f.group === "simple");
  const advanced = fields.filter((f) => f.group === "advanced");
  const anyAuto = fields.some((f) => isAuto(f, valueOf(node.config, f)));
  const explanations = status?.explanations ?? [];
  const fieldError = (key: string) => problems.find((p) => p.field === key && !p.fix)?.message ?? null;
  const stepProblems = problems.filter((p) => p.fix || !p.field || !fields.some((f) => f.key === p.field));

  const field = (f: (typeof fields)[number]) => (
    <FieldInput key={f.key} field={f} value={valueOf(node.config, f)} disabled={readOnly} error={fieldError(f.key)}
      onChange={(v) => onConfig({ [f.key]: v })} />
  );

  return (
    <section aria-label={t("Step settings")} className="flex min-h-0 flex-col">
      <header className="flex items-start gap-3 border-b border-neutral-200 px-4 py-4">
        <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl ring-1 [&_svg]:size-5", CATEGORY_TINT[nodeType?.category ?? "data"])}>
          <StepIcon name={nodeType?.icon ?? ""} />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h2 className="text-base font-semibold text-neutral-900">{t(nodeType?.label ?? node.type)}</h2>
          {nodeType?.help && <p className="text-xs leading-relaxed text-neutral-500">{t(nodeType.help)}</p>}
        </div>
        <IconButton label={t("Close")} onClick={onClose}><IconX className="size-4" /></IconButton>
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-4 py-4">
        {stepProblems.length > 0 && <ProblemList problems={stepProblems} onFix={onFix} readOnly={readOnly} />}

        {simple.length === 0 && advanced.length === 0 && (
          <p className="text-sm text-neutral-500">{t("This step has nothing to set. It just works.")}</p>
        )}
        {simple.map(field)}

        {anyAuto && (
          <div className="flex flex-col gap-1.5 rounded-xl border border-brand-200 bg-brand-50/70 px-3 py-2.5">
            <span className="flex items-center gap-1.5 text-xs font-bold text-brand-800">
              <IconSparkles className="size-3.5" aria-hidden />
              {t("Auto chose:")}
            </span>
            {explanations.length > 0 ? (
              <ul className="flex flex-col gap-1 text-[13px] leading-snug text-neutral-700">
                {explanations.map((e) => <li key={e}>{t(e)}</li>)}
              </ul>
            ) : (
              <p className={cn("text-[13px] text-neutral-600", checking && "animate-shimmer")}>
                {checking ? t("Working out the details…") : t("Autopilot fills this in when it works out the price.")}
              </p>
            )}
          </div>
        )}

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

      {!readOnly && (
        <footer className="border-t border-neutral-200 px-4 py-3">
          <Button variant="danger" size="sm" onClick={onRemove}>
            <IconTrash aria-hidden />
            {t("Remove this step")}
          </Button>
        </footer>
      )}
    </section>
  );
}
