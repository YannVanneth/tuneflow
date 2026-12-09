"use client";

// One example in the review table: the conversation in plain words ("Customer" / "Your AI"), what the quality
// checks noticed, and the row's actions. Clicking the row opens it for editing in place, one box per turn.

import {
  IconCopyPlus, IconFlask, IconPencil, IconThumbDown, IconThumbDownFilled, IconThumbUp, IconThumbUpFilled, IconTrash,
} from "@tabler/icons-react";
import { useEffect, useRef, useState } from "react";
import { Badge, Button, IconButton, Popover } from "@/components/kit";
import { money } from "@/components/runs/format";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { ExampleOut, Message } from "@/lib/builds-types";
import { ISSUE, MORE_N, ROLE_LABEL } from "./labels";

export type RowProps = {
  example: ExampleOut;
  /** The row's number in the whole list (1-based). */
  n: number;
  active: boolean;
  editing: boolean;
  /** About what "More like this" costs, in dollars. */
  moreCost: number;
  /** A row just made by "More like this". */
  fresh?: boolean;
  onActivate: () => void;
  onEdit: () => void;
  onCancel: () => void;
  /** Resolves true when saved (the editor closes), false to keep editing. */
  onSave: (messages: Message[]) => Promise<boolean> | boolean | void;
  onRate: (rating: number) => void;
  onToggleTest: () => void;
  onDelete: () => void;
  onMore: () => Promise<void> | void;
};

function RoleTag({ role }: { role: Message["role"] }) {
  const { t } = useI18n();
  return (
    <span className={cn("w-24 shrink-0 pt-px text-[11px] leading-snug font-bold tracking-wide break-words uppercase",
      role === "assistant" ? "text-brand-600" : role === "system" ? "text-neutral-400" : "text-neutral-500")}>
      {t(ROLE_LABEL[role])}
    </span>
  );
}

function Editor({ example, onSave, onCancel }: Pick<RowProps, "example" | "onSave" | "onCancel">) {
  const { t, num } = useI18n();
  const [draft, setDraft] = useState<Message[]>(() => example.messages.map((m) => ({ ...m })));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const first = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const el = first.current;
    if (!el) return;
    el.focus();
    el.setSelectionRange(el.value.length, el.value.length);
  }, []);

  const save = async () => {
    if (draft.some((m) => !m.content.trim())) return setError(t("Every part needs some text. Delete the example if you don't want it."));
    setError(null);
    setBusy(true);
    try {
      if ((await onSave(draft.map((m) => ({ ...m, content: m.content.trim() })))) === false) setBusy(false);
    } catch {
      setBusy(false);
    }
  };
  const key = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onCancel(); }
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void save(); }
  };

  return (
    <div className="flex flex-col gap-2.5" onKeyDown={key}>
      {draft.map((m, i) => (
        <div key={i} className="flex flex-col gap-1">
          <span className={cn("text-[11px] font-bold tracking-wide uppercase", m.role === "assistant" ? "text-brand-600" : "text-neutral-500")}>
            {t(ROLE_LABEL[m.role])}
          </span>
          <textarea
            ref={i === 0 ? first : undefined}
            aria-label={t("{who} (turn {n})", { who: t(ROLE_LABEL[m.role]), n: num(i + 1) })}
            value={m.content}
            rows={Math.min(10, Math.max(2, Math.ceil(m.content.length / 90) + m.content.split("\n").length - 1))}
            disabled={busy}
            onChange={(e) => setDraft((d) => d.map((x, j) => (j === i ? { ...x, content: e.target.value } : x)))}
            className="w-full resize-y rounded-lg border border-neutral-200 bg-white px-3 py-2 text-sm leading-relaxed outline-none transition focus:border-brand-500 focus:ring-4 focus:ring-brand-500/15 disabled:opacity-60"
          />
        </div>
      ))}
      {error && <p role="alert" className="text-xs font-medium text-red-600">{error}</p>}
      <div className="flex items-center gap-2">
        <Button size="sm" variant="primary" onClick={save} loading={busy}>{t("Save")}</Button>
        <Button size="sm" variant="ghost" onClick={onCancel} disabled={busy}>{t("Cancel")}</Button>
        <span className="ml-1 hidden text-xs text-neutral-400 sm:inline">{t("Ctrl + Enter saves · Esc cancels")}</span>
      </div>
    </div>
  );
}

function MoreLikeThis({ cost, onMore }: { cost: number; onMore: RowProps["onMore"] }) {
  const { t, num } = useI18n();
  const anchor = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { await onMore(); } finally { setBusy(false); setOpen(false); }
  };
  return (
    <>
      <IconButton ref={anchor} label={t("More like this")} active={open} onClick={() => setOpen((o) => !o)}>
        <IconCopyPlus />
      </IconButton>
      <Popover anchor={anchor} open={open} onClose={() => !busy && setOpen(false)} className="w-64 p-3.5">
        <div className="flex flex-col gap-2.5 text-sm">
          <p className="font-semibold text-neutral-900">{t("More like this")}</p>
          <p className="text-[13px] text-neutral-500">
            {t("Write {n} new examples in the same spirit. Costs about {cost}.", { n: num(MORE_N), cost: money(cost, num) })}
          </p>
          <div className="flex gap-2">
            <Button size="sm" variant="primary" loading={busy} onClick={go}>{t("Write {n} more", { n: num(MORE_N) })}</Button>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => setOpen(false)}>{t("Cancel")}</Button>
          </div>
        </div>
      </Popover>
    </>
  );
}

export function ExampleRow(p: RowProps) {
  const { t, num } = useI18n();
  const { example: ex, active, editing } = p;
  const ref = useRef<HTMLTableRowElement>(null);
  useEffect(() => {
    if (active) ref.current?.scrollIntoView?.({ block: "nearest" });
  }, [active]);

  return (
    <tr
      ref={ref}
      aria-selected={active}
      data-example={ex.id}
      onClick={() => { p.onActivate(); if (!editing) p.onEdit(); }}
      className={cn(
        "group relative border-b border-neutral-200/80 align-top transition-colors last:border-b-0 max-sm:flex max-sm:flex-col",
        editing ? "bg-brand-50/60" : active ? "bg-brand-50/40" : "cursor-pointer hover:bg-neutral-50",
        p.fresh && !active && "bg-emerald-50/50",
      )}
    >
      <td className={cn("w-12 border-l-2 py-3 pr-1 pl-3 text-right font-mono text-xs tabular-nums text-neutral-400 max-sm:hidden",
        active ? "border-l-brand-500 text-brand-600" : "border-l-transparent")}>
        {num(p.n)}
      </td>

      <td className={cn("min-w-0 py-3 pr-3 pl-2 max-sm:block max-sm:border-l-2 max-sm:pb-1 max-sm:pl-3",
        active ? "max-sm:border-l-brand-500" : "max-sm:border-l-transparent")}>
        {editing ? (
          <div onClick={(e) => e.stopPropagation()}>
            <Editor example={ex} onSave={p.onSave} onCancel={p.onCancel} />
          </div>
        ) : (
          <div className="flex flex-col gap-1.5">
            {ex.messages.map((m, i) => (
              <div key={i} className="flex gap-3 text-sm leading-relaxed max-sm:flex-col max-sm:gap-0.5">
                <RoleTag role={m.role} />
                <p className={cn("min-w-0 flex-1 whitespace-pre-line break-words",
                  m.role === "assistant" ? "text-neutral-900" : "text-neutral-700", !active && "line-clamp-3")}>
                  {m.content}
                </p>
              </div>
            ))}
          </div>
        )}
      </td>

      <td className="hidden w-56 py-3 pr-3 md:table-cell">
        <div className="flex flex-wrap gap-1">
          {ex.issues.map((code) => (
            <span key={code} title={t(ISSUE[code].hint)}><Badge tone="review">{t(ISSUE[code].label)}</Badge></span>
          ))}
          {ex.is_test && <Badge tone="brand">{t("Test question")}</Badge>}
          {ex.origin === "edited" && <Badge>{t("Edited")}</Badge>}
          {ex.origin === "manual" && <Badge>{t("Added by you")}</Badge>}
          {p.fresh && <Badge tone="done">{t("New")}</Badge>}
        </div>
        {ex.source_name && (
          <p className="mt-1.5 truncate text-xs text-neutral-400" title={ex.source_name}>{t("from {file}", { file: ex.source_name })}</p>
        )}
      </td>

      <td className="w-px py-2 pr-2 max-sm:block max-sm:w-auto max-sm:pt-0 max-sm:pl-2" onClick={(e) => e.stopPropagation()}>
        <div className="flex flex-wrap items-center gap-0.5">
          <IconButton label={t("Good example")} aria-pressed={ex.rating === 1} active={ex.rating === 1}
            className={cn(ex.rating === 1 && "bg-emerald-500/10 text-emerald-600")} onClick={() => p.onRate(ex.rating === 1 ? 0 : 1)}>
            {ex.rating === 1 ? <IconThumbUpFilled /> : <IconThumbUp />}
          </IconButton>
          <IconButton label={t("Bad example")} aria-pressed={ex.rating === -1} active={ex.rating === -1}
            className={cn(ex.rating === -1 && "bg-red-500/10 text-red-600")} onClick={() => p.onRate(ex.rating === -1 ? 0 : -1)}>
            {ex.rating === -1 ? <IconThumbDownFilled /> : <IconThumbDown />}
          </IconButton>
          <IconButton label={t("Test question")} aria-pressed={ex.is_test} active={ex.is_test} onClick={p.onToggleTest}>
            <IconFlask />
          </IconButton>
          <span className="opacity-60 transition-opacity group-hover:opacity-100 group-aria-selected:opacity-100">
            <MoreLikeThis cost={p.moreCost} onMore={p.onMore} />
          </span>
          <IconButton label={t("Edit")} disabled={editing} className={cn("hidden opacity-60 group-hover:opacity-100 sm:inline-grid", editing && "invisible")}
            onClick={() => { p.onActivate(); p.onEdit(); }}>
            <IconPencil />
          </IconButton>
          <IconButton label={t("Delete")} className="opacity-60 hover:bg-red-50 hover:text-red-600 group-hover:opacity-100" onClick={p.onDelete}>
            <IconTrash />
          </IconButton>
        </div>
      </td>
    </tr>
  );
}
