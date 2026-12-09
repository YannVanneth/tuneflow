"use client";
// One step on the canvas: a calm card with the step's icon and name, what Autopilot chose (the check's summary chip)
// and a small badge when something on it needs fixing. The same card is used in the narrow-screen list.

import {
  IconAlertTriangleFilled, IconBrain, IconBox, IconChecklist, IconCloudUpload, IconCpu, IconDeviceLaptop, IconFiles,
  IconSchool, IconSparkles,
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

export type StepData = { type: NodeTypeId };
export type StepNodeType = Node<StepData, "step">;

/** What every step card needs to know, shared by the editor so the cards stay small. */
export type StepContext = {
  nodeTypes: NodeType[];
  status: (id: string) => NodeStatus | null;
  problems: (id: string) => Problem[];
  /** True while the first check is still running. */
  checking: boolean;
};
export const StepCtx = createContext<StepContext>({ nodeTypes: [], status: () => null, problems: () => [], checking: false });

export function StepCard({ id, type, selected, className }: { id: string; type: NodeTypeId; selected?: boolean; className?: string }) {
  const { t, num } = useI18n();
  const { nodeTypes, status, problems, checking } = useContext(StepCtx);
  const nt = nodeTypes.find((n) => n.type === type);
  const summary = status(id)?.summary ?? null;
  const n = problems(id).length;
  const tint = CATEGORY_TINT[nt?.category ?? "data"];
  return (
    <div className={cn(
      "relative flex w-[220px] items-start gap-3 rounded-2xl border bg-white p-3 text-left shadow-sm transition",
      selected ? "border-brand-500 ring-4 ring-brand-500/15" : "border-neutral-200 hover:border-brand-300",
      n > 0 && !selected && "border-red-300",
      className,
    )}>
      <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl ring-1 [&_svg]:size-5", tint)}>
        <StepIcon name={nt?.icon ?? ""} />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="truncate text-sm font-semibold text-neutral-900">{t(nt?.label ?? type)}</span>
        {summary ? (
          <span className="inline-flex max-w-full items-center gap-1 self-start rounded-full bg-brand-500/10 px-2 py-0.5 text-[11px] font-semibold text-brand-700">
            <IconSparkles className="size-3 shrink-0" aria-hidden />
            <span className="truncate">{t(summary)}</span>
          </span>
        ) : checking ? (
          <span aria-hidden className="h-4 w-24 animate-shimmer rounded-full bg-neutral-100" />
        ) : (
          <span className="text-[11px] text-neutral-500">{t(nt?.required ? "Ready to set up" : "Optional step")}</span>
        )}
      </span>
      {n > 0 && (
        <span
          aria-label={n === 1 ? t("1 thing to fix") : t("{n} things to fix", { n })}
          className="absolute -top-2 -right-2 inline-flex h-5 min-w-5 items-center justify-center gap-0.5 rounded-full bg-red-500 px-1.5 text-[11px] font-bold text-white shadow-sm"
        >
          <IconAlertTriangleFilled className="size-3" aria-hidden />
          {num(n)}
        </span>
      )}
    </div>
  );
}

/** The step as an @xyflow/react node: the card plus a dot on each side to draw lines from and to. */
export function StepNode({ id, data, selected, isConnectable }: NodeProps<StepNodeType>) {
  const handle = "!size-3 !border-2 !border-white !bg-brand-500 !shadow-sm";
  return (
    <>
      <Handle type="target" position={Position.Left} isConnectable={isConnectable} className={handle} />
      <StepCard id={id} type={data.type} selected={selected} />
      <Handle type="source" position={Position.Right} isConnectable={isConnectable} className={handle} />
    </>
  );
}
