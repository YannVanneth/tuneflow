"use client";

// Building blocks of the new-training page: a numbered step, the training-file drop zone and the choice cards.

import { IconCheck, IconCircleCheckFilled, IconFileText, IconUpload } from "@tabler/icons-react";
import { motion } from "motion/react";
import { useRef, useState } from "react";
import { Button, Card, KmSub, Progress, Spinner } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { DatasetOut } from "@/lib/runs-types";

/** One numbered step: a blueprint-style number, a title, one plain line, then the content. */
export function Step({ n, title, km, hint, done, children, delay = 0 }: {
  n: number; title: string; km: string; hint: string; done?: boolean; children: React.ReactNode; delay?: number;
}) {
  const { num } = useI18n();
  return (
    <motion.section aria-label={title} initial={{ opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.35, delay }}>
      <Card className="flex flex-col gap-4 p-5">
        <header className="flex items-start gap-3.5">
          <span className={cn("grid size-9 shrink-0 place-items-center rounded-full border-2 text-sm font-bold tabular-nums transition-colors",
            done ? "border-emerald-500 bg-emerald-500 text-white" : "border-dashed border-brand-400 bg-brand-50 text-brand-700")}>
            {done ? <IconCheck size={17} stroke={3} /> : num(n)}
          </span>
          <div className="flex min-w-0 flex-col">
            <h2 className="text-base font-semibold tracking-tight text-neutral-900">{title}</h2>
            <KmSub className="text-[11px] text-neutral-500">{km}</KmSub>
            <p className="text-[13px] text-neutral-500">{hint}</p>
          </div>
        </header>
        {children}
      </Card>
    </motion.section>
  );
}

export type FileState =
  | { kind: "empty" }
  | { kind: "uploading"; name: string; progress: number }
  | { kind: "ready"; dataset: DatasetOut }
  | { kind: "error"; message: string };

/** Drag a .jsonl file here or choose one; shows upload progress, then a summary or the plain error. */
export function FileDrop({ state, onFile }: { state: FileState; onFile: (f: File) => void }) {
  const { t, num, lang } = useI18n();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const choose = () => input.current?.click();

  const picker = (
    <input ref={input} type="file" accept=".jsonl,application/jsonl,application/x-ndjson" aria-label={t("Choose a file")} className="sr-only"
      onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }} />
  );

  if (state.kind === "uploading") {
    return (
      <div className="flex flex-col gap-2.5 rounded-xl border border-brand-200 bg-brand-50/60 px-4 py-4">
        <div className="flex items-center gap-2.5 text-sm">
          <Spinner className="text-brand-600" />
          <span className="min-w-0 flex-1 truncate font-medium">{state.name}</span>
          <span className="text-xs font-semibold text-brand-700 tabular-nums">{num(Math.round(state.progress * 100))}%</span>
        </div>
        <Progress value={state.progress} />
        <p className="text-xs text-neutral-500">{t("Uploading and checking your file…")}</p>
      </div>
    );
  }

  if (state.kind === "ready") {
    const d = state.dataset;
    const what = d.format === "chat" ? "{n} conversations, ready" : "{n} examples, ready";
    return (
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-emerald-500/30 bg-emerald-50 px-4 py-3.5">
        <IconCircleCheckFilled size={26} className="shrink-0 text-emerald-600" />
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm font-semibold text-neutral-900" title={d.filename}>{d.filename}</span>
          <span className="text-[13px] text-emerald-800">
            {t(what, { n: num(d.n_examples.toLocaleString("en-US")) })}
            {d.created_at && <> · {t("Made {date}", { date: new Date(d.created_at).toLocaleDateString(lang === "km" ? "km-KH" : "en-US", { day: "numeric", month: "short", year: "numeric" }) })}</>}
          </span>
        </div>
        <Button size="sm" onClick={choose}>{t("Choose another file")}</Button>
        {picker}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      <div
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files?.[0]; if (f) onFile(f); }}
        className={cn("blueprint-grid flex flex-col items-center gap-3 rounded-xl border-2 border-dashed px-6 py-9 text-center transition-colors",
          over ? "border-brand-500 bg-brand-100/70" : "border-brand-300 bg-brand-50/50")}
      >
        <div className="relative">
          <div aria-hidden className="absolute -inset-3 rounded-full bg-brand-500/15 blur-xl" />
          <div className="relative grid size-12 place-items-center rounded-2xl border border-brand-500/20 bg-white text-brand-600 shadow-sm">
            {over ? <IconFileText size={24} /> : <IconUpload size={24} />}
          </div>
        </div>
        <div className="flex flex-col gap-0.5">
          <p className="text-sm font-semibold text-neutral-800">{t("Drag your training file here")}</p>
          <p className="text-xs text-neutral-500">{t("A .jsonl file with your example conversations, up to 200 MB.")}</p>
        </div>
        <Button variant="primary" onClick={choose}>{t("Choose a file")}</Button>
        {picker}
      </div>
      {state.kind === "error" && <p role="alert" className="text-[13px] font-medium text-red-600">{state.message}</p>}
    </div>
  );
}

/** A big pickable card in a radio group. */
export function ChoiceCard({ selected, onSelect, icon, title, hint, badge, aside }: {
  selected: boolean; onSelect: () => void; icon: React.ReactNode; title: string; hint: string;
  badge?: React.ReactNode; aside?: React.ReactNode;
}) {
  return (
    <button type="button" role="radio" aria-checked={selected} onClick={onSelect}
      className={cn("group relative flex h-full flex-col gap-2 rounded-xl border bg-white p-3.5 text-left transition-all outline-none focus-visible:ring-4 focus-visible:ring-brand-500/20",
        selected ? "border-brand-500 shadow-md shadow-brand-900/10 ring-1 ring-brand-500" : "border-neutral-200 hover:border-brand-300 hover:bg-brand-50/40")}>
      <div className="flex items-start justify-between gap-2">
        <span className={cn("grid size-9 place-items-center rounded-lg transition-colors [&_svg]:size-5",
          selected ? "bg-brand-600 text-white" : "bg-brand-500/10 text-brand-600")}>{icon}</span>
        <span className="flex items-center gap-2">
          {badge}
          <span aria-hidden className={cn("grid size-5 place-items-center rounded-full border-2 transition-colors",
            selected ? "border-brand-600 bg-brand-600 text-white" : "border-neutral-300")}>
            {selected && <IconCheck size={12} stroke={3.5} />}
          </span>
        </span>
      </div>
      <span className="text-sm font-semibold text-neutral-900">{title}</span>
      <span className="text-xs leading-relaxed text-neutral-500">{hint}</span>
      {aside && <span className="mt-auto pt-1">{aside}</span>}
    </button>
  );
}
