"use client";

// "Start this training?": the price again, how long it takes and where the result goes, before anything is rented.

import { IconRocket } from "@tabler/icons-react";
import { Button, Modal } from "@/components/kit";
import { formatDuration, formatUsd } from "@/components/new-run/cost";
import { PRODUCT_NAME } from "@/lib/brand";
import { useI18n } from "@/lib/i18n";
import type { Estimate } from "@/lib/runs-types";
import type { Graph, NodeType } from "@/lib/workflow-types";

/** Where the trained AI ends up, in plain words, from the graph's save steps. */
export function savedTo(graph: Graph, nodeTypes: NodeType[], t: (en: string, v?: Record<string, string>) => string): string[] {
  const label = (type: string) => t(nodeTypes.find((n) => n.type === type)?.label ?? type);
  const out: string[] = [];
  for (const n of graph.nodes) {
    if (n.type === "save_hf") {
      const repo = typeof n.config.repo === "string" && n.config.repo.trim() ? n.config.repo.trim() : null;
      out.push(repo ? `${label("save_hf")}: ${repo}` : label("save_hf"));
    } else if (n.type === "save_gguf") {
      out.push(label("save_gguf"));
    }
  }
  return out.length ? out : [t("Here in {product}", { product: PRODUCT_NAME })];
}

export function StartDialog({ open, onClose, estimate, ready, graph, nodeTypes, starting, error, onConfirm }: {
  open: boolean; onClose: () => void;
  /** The newest price; the dialog follows it if it changes while open. */
  estimate: Estimate | null;
  /** False while the price is being checked again: confirming waits. */
  ready: boolean;
  graph: Graph; nodeTypes: NodeType[];
  starting: boolean; error: string | null;
  onConfirm: () => void;
}) {
  const { t, num } = useI18n();
  const usd = (n: number) => formatUsd(n, num);
  return (
    <Modal open={open} onClose={() => !starting && onClose()} title={t("Start this training?")}>
      <div className="flex flex-col gap-4">
        {estimate ? (
          <dl className="flex flex-col divide-y divide-neutral-100 rounded-xl border border-neutral-200 text-sm">
            <Row k={t("Estimated cost")} v={`${usd(estimate.usd)} · ${formatDuration(estimate.hours, t, num)}`} strong />
            <Row k={t("Most it can cost")} v={t("at most {usd}", { usd: usd(estimate.usd_high) })} />
            <Row k={t("Saved to")} v={savedTo(graph, nodeTypes, t).join(" · ")} />
          </dl>
        ) : (
          <p className="text-sm text-neutral-500">{t("Working out the price…")}</p>
        )}
        <p className="text-[13px] leading-relaxed text-neutral-500">
          {t("A computer is rented only after you press Start. It is always switched off at the end, so nothing keeps charging.")}
        </p>
        {error && <p role="alert" className="text-[13px] font-medium text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose} disabled={starting}>{t("Cancel")}</Button>
          <Button variant="primary" loading={starting} disabled={!ready || !estimate} onClick={onConfirm}>
            <IconRocket />
            {estimate ? t("Yes, start (at most {usd})", { usd: usd(estimate.usd_high) }) : t("Yes, start")}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

function Row({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 px-3 py-2">
      <dt className="text-neutral-500">{k}</dt>
      <dd className={strong ? "font-semibold text-neutral-900" : "text-right text-neutral-800"}>{v}</dd>
    </div>
  );
}
