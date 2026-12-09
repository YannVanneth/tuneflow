"use client";
// One step on the canvas, drawn like a node in a node editor: a rounded tile with the step's icon in the middle, its
// name and what Autopilot chose underneath, a dot on each side for the lines, a badge for what needs fixing (or a
// small check when it is ready) and, on hover, a little toolbar to open or delete it. The last step has a "+" after
// it. The narrow-screen list uses the flatter StepCard.

import {
  IconAlertTriangleFilled, IconBrain, IconBox, IconCheck, IconChecklist, IconCloudUpload, IconCpu, IconDeviceLaptop,
  IconFiles, IconMaximize, IconPlus, IconSchool, IconSparkles, IconTrash,
} from "@tabler/icons-react";
import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { createContext, useContext } from "react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Category, NodeStatus, NodeType, NodeTypeId, Problem } from "@/lib/workflow-types";

const ICONS: Record<string, typeof IconBox> = {
  IconFiles, IconBrain, IconSchool, IconCpu, IconChecklist, IconCloudUpload, IconDeviceLaptop,
};

export function StepIcon({ name, className }: { name: string; className?: string }) {
  const Icon = ICONS[name] ?? IconBox;
  return <Icon className={className} aria-hidden />;
}

/** Each kind of step gets its own soft tint: blueprint blue, Romduol gold and leaf, coral for saving. */
export const CATEGORY_TINT: Record<Category, string> = {
  data: "bg-brand-50 text-brand-700 ring-brand-200",
  brain: "bg-[#fff6d8] text-[#8a6420] ring-[#f3dd9a]",
  teach: "bg-[#f1f6e8] text-[#55703a] ring-[#cfe0b4]",
  compute: "bg-sky-50 text-sky-700 ring-sky-200",
  check: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  save: "bg-accent-50 text-accent-700 ring-accent-100",
};

/** How a step looks while the AI helper's proposed changes are previewed. */
export type PreviewMark = "added" | "changed" | "removed";

export type StepData = { type: NodeTypeId };
export type StepNodeType = Node<StepData, "step">;

/** What every step needs to know, shared by the editor so the steps stay small. */
export type StepContext = {
  nodeTypes: NodeType[];
  status: (id: string) => NodeStatus | null;
  problems: (id: string) => Problem[];
  /** True while the first check is still running. */
  checking: boolean;
  /** No toolbar and no "+" (read-only, or while proposed changes are previewed). */
  locked?: boolean;
  preview?: (id: string) => PreviewMark | null;
  /** True for a step no line leaves from: it gets a "+" after it. */
  isEnd?: (id: string) => boolean;
  onOpen?: (id: string) => void;
  onDelete?: (id: string) => void;
  onAddAfter?: (id: string) => void;
};
export const StepCtx = createContext<StepContext>({ nodeTypes: [], status: () => null, problems: () => [], checking: false });

function useStep(id: string, type: NodeTypeId) {
  const { t } = useI18n();
  const ctx = useContext(StepCtx);
  const nt = ctx.nodeTypes.find((n) => n.type === type);
  return {
    ctx, nt,
    label: t(nt?.label ?? type),
    summary: ctx.status(id)?.summary ?? null,
    ready: ctx.status(id) != null,
    problemCount: ctx.problems(id).length,
    mark: ctx.preview?.(id) ?? null,
  };
}

function ProblemBadge({ n, className }: { n: number; className?: string }) {
  const { t, num } = useI18n();
  return (
    <span aria-label={n === 1 ? t("1 thing to fix") : t("{n} things to fix", { n })}
      className={cn("inline-flex h-5 min-w-5 items-center justify-center gap-0.5 rounded-full bg-red-500 px-1.5 text-[11px] font-bold text-white shadow-sm ring-2 ring-white", className)}>
      <IconAlertTriangleFilled className="size-3" aria-hidden />
      {num(n)}
    </span>
  );
}

function SummaryChip({ summary, checking, required }: { summary: string | null; checking: boolean; required?: boolean }) {
  const { t } = useI18n();
  if (summary) {
    return (
      <span className="inline-flex max-w-full items-center gap-1 rounded-full bg-brand-500/10 px-2 py-0.5 text-[11px] font-semibold text-brand-700">
        <IconSparkles className="size-3 shrink-0" aria-hidden />
        <span className="truncate">{t(summary)}</span>
      </span>
    );
  }
  if (checking) return <span aria-hidden className="h-4 w-24 animate-shimmer rounded-full bg-neutral-200/70" />;
  return <span className="text-[11px] text-neutral-500">{t(required ? "Ready to set up" : "Optional step")}</span>;
}

const MARK_TEXT: Record<PreviewMark, string> = { added: "New", changed: "Changed", removed: "Removed" };

/** The flat card of the narrow-screen list. */
export function StepCard({ id, type, selected, className }: { id: string; type: NodeTypeId; selected?: boolean; className?: string }) {
  const { ctx, nt, label, summary, problemCount } = useStep(id, type);
  return (
    <div className={cn(
      "relative flex w-[220px] items-center gap-3 rounded-2xl border bg-white p-3 text-left shadow-sm transition",
      selected ? "border-brand-500 ring-4 ring-brand-500/15" : "border-neutral-200 hover:border-brand-300",
      problemCount > 0 && !selected && "border-red-300",
      className,
    )}>
      <span className={cn("grid size-11 shrink-0 place-items-center rounded-xl ring-1 [&_svg]:size-6", CATEGORY_TINT[nt?.category ?? "data"])}>
        <StepIcon name={nt?.icon ?? ""} />
      </span>
      <span className="flex min-w-0 flex-1 flex-col items-start gap-1">
        <span className="truncate text-sm font-semibold text-neutral-900">{label}</span>
        <SummaryChip summary={summary} checking={ctx.checking} required={nt?.required} />
      </span>
      {problemCount > 0 && <ProblemBadge n={problemCount} className="absolute -top-2 -right-2" />}
    </div>
  );
}

/** The step as an @xyflow/react node. */
export function StepNode({ id, data, selected, isConnectable }: NodeProps<StepNodeType>) {
  const { t } = useI18n();
  const { ctx, nt, label, summary, ready, problemCount, mark } = useStep(id, data.type);
  const tint = CATEGORY_TINT[nt?.category ?? "data"];
  const handle = "!size-3 !border-2 !border-white !bg-brand-500 !shadow-sm";
  const end = !ctx.locked && !!ctx.isEnd?.(id);
  return (
    <div className="group/step relative flex w-[150px] flex-col items-center gap-2" data-step={id}>
      {!ctx.locked && (
        <div className="nodrag nopan absolute -top-10 left-1/2 flex -translate-x-1/2 items-center gap-0.5 rounded-lg border border-neutral-200 bg-white p-0.5 opacity-0 shadow-sm transition-opacity group-hover/step:opacity-100 group-focus-within/step:opacity-100 [.selected_&]:opacity-100">
          <button type="button" aria-label={t("Open {step}", { step: label })} title={t("Open")}
            onClick={(e) => { e.stopPropagation(); ctx.onOpen?.(id); }}
            className="grid size-7 place-items-center rounded-md text-neutral-500 hover:bg-neutral-100 hover:text-neutral-900">
            <IconMaximize className="size-4" aria-hidden />
          </button>
          <button type="button" aria-label={t("Delete {step}", { step: label })} title={t("Delete")}
            onClick={(e) => { e.stopPropagation(); ctx.onDelete?.(id); }}
            className="grid size-7 place-items-center rounded-md text-neutral-500 hover:bg-red-50 hover:text-red-600">
            <IconTrash className="size-4" aria-hidden />
          </button>
        </div>
      )}

      <div data-preview={mark ?? undefined} className={cn(
        "relative grid size-[84px] place-items-center rounded-[22px] border-2 bg-white shadow-sm transition",
        selected ? "border-brand-500 ring-4 ring-brand-500/20" : "border-neutral-200 group-hover/step:border-brand-300",
        problemCount > 0 && !selected && "border-red-300",
        mark === "added" && "border-dashed border-brand-500 bg-brand-50/80 ring-4 ring-brand-500/15",
        mark === "changed" && "border-accent-400 ring-4 ring-accent-400/25",
        mark === "removed" && "border-dashed border-neutral-300 opacity-45",
      )}>
        <Handle type="target" position={Position.Left} isConnectable={isConnectable} className={handle} />
        <span className={cn("grid size-14 place-items-center rounded-2xl ring-1 [&_svg]:size-8", tint)}>
          <StepIcon name={nt?.icon ?? ""} />
        </span>
        {problemCount > 0 ? (
          <ProblemBadge n={problemCount} className="absolute -top-2 -right-2" />
        ) : ready && !mark ? (
          <span aria-label={t("Ready")} className="absolute -right-1.5 -bottom-1.5 grid size-5 place-items-center rounded-full bg-emerald-500 text-white ring-2 ring-white">
            <IconCheck className="size-3" stroke={3} aria-hidden />
          </span>
        ) : null}
        {mark && (
          <span className={cn("absolute -top-2.5 left-1/2 -translate-x-1/2 rounded-full px-1.5 py-px text-[10px] font-bold whitespace-nowrap shadow-sm",
            mark === "added" && "bg-brand-600 text-white", mark === "changed" && "bg-accent-500 text-white",
            mark === "removed" && "bg-neutral-500 text-white")}>
            {t(MARK_TEXT[mark])}
          </span>
        )}
        <Handle type="source" position={Position.Right} isConnectable={isConnectable} className={handle} />
        {end && (
          <span className="nodrag nopan absolute top-1/2 left-full flex -translate-y-1/2 items-center">
            <span aria-hidden className="h-0.5 w-7 bg-neutral-300" />
            <button type="button" aria-label={t("Add a step after {step}", { step: label })} title={t("Add a step")}
              onClick={(e) => { e.stopPropagation(); ctx.onAddAfter?.(id); }}
              className="grid size-7 place-items-center rounded-lg border-2 border-neutral-300 bg-white text-neutral-500 shadow-sm transition hover:border-brand-500 hover:text-brand-600">
              <IconPlus className="size-4" aria-hidden />
            </button>
          </span>
        )}
      </div>

      <span className="flex w-full flex-col items-center gap-1 text-center">
        <span className="line-clamp-2 text-[13px] leading-tight font-semibold text-neutral-900">{label}</span>
        <SummaryChip summary={summary} checking={ctx.checking} required={nt?.required} />
      </span>
    </div>
  );
}
