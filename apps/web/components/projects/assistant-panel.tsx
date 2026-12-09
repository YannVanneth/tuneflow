"use client";

// "Ask AI": a chat docked on the right of the canvas (the whole screen on a phone). The person says what they want in
// their own words; the AI answers in plain text and may propose changes, listed in plain words on a card and shown on
// the canvas at once. Apply puts them on the canvas (with Undo); Discard puts the canvas back. Nothing is saved or
// started by the AI. Each answer shows what it cost. The conversation lives in the page, not across reloads.

import { IconArrowUp, IconCheck, IconSparkles, IconX } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Button, IconButton, Spinner } from "@/components/kit";
import { formatUsd } from "@/components/new-run/cost";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { AssistantMessage, AssistantReply, AssistantRequest, Graph, GraphOp, NodeType } from "@/lib/workflow-types";

/** One line of the conversation. */
export type ChatItem =
  | { id: number; role: "user"; content: string }
  | { id: number; role: "assistant"; content: string; reply: AssistantReply; state: "proposed" | "applied" | "discarded" | "none" }
  | { id: number; role: "error"; content: string };

type T = (en: string, v?: Record<string, string | number>) => string;

const SUGGESTIONS = ["Make it cheaper", "Give better answers", "Save it to Hugging Face"];
const MAX_MESSAGES = 30;

/** A proposed change in plain words: "Add: Save to Hugging Face", "Change Teach → How carefully: Thorough". */
export function describeOp(op: GraphOp, graph: Graph, nodeTypes: NodeType[], t: T): string[] {
  const typeOf = (type: string) => nodeTypes.find((n) => n.type === type);
  const stepLabel = (id: string) => {
    const n = graph.nodes.find((x) => x.id === id);
    return n ? t(typeOf(n.type)?.label ?? n.type) : t("a step");
  };
  switch (op.op) {
    case "add_step": return [t("Add: {step}", { step: t(typeOf(op.type)?.label ?? op.type) })];
    case "remove_step": return [t("Remove: {step}", { step: stepLabel(op.node_id) })];
    case "rename_project": return [t("Rename the project: {name}", { name: op.name })];
    case "set_config": {
      const node = graph.nodes.find((x) => x.id === op.node_id);
      const fields = (node && typeOf(node.type)?.fields) ?? [];
      return Object.entries(op.config).map(([key, value]) => {
        const f = fields.find((x) => x.key === key);
        const shown = value == null || (f?.kind === "model" && value === "auto") ? t("Auto")
          : f?.options?.find((o) => o.value === value) ? t(f.options.find((o) => o.value === value)!.label)
          : typeof value === "boolean" ? t(value ? "On" : "Off")
          : f?.kind === "money" && typeof value === "number" ? formatUsd(value)
          : String(value);
        return t("Change {step} → {setting}: {value}", { step: stepLabel(op.node_id), setting: t(f?.label ?? key), value: shown });
      });
    }
  }
}

/** What an answer cost: "$0.001" for a fraction of a cent, "$0.12" otherwise. */
export function formatCost(usd: number, num: (s: string) => string): string {
  return usd > 0 && usd < 0.01 ? `$${num(usd.toFixed(3))}` : formatUsd(usd, num);
}

export function AssistantPanel({ projectId, graph, nodeTypes, items, setItems, onPreview, onApply, onClose, fullScreen }: {
  projectId: string;
  /** The canvas as it is now, unsaved edits included. */
  graph: Graph;
  nodeTypes: NodeType[];
  items: ChatItem[];
  setItems: React.Dispatch<React.SetStateAction<ChatItem[]>>;
  /** Show proposed changes on the canvas (null puts it back). */
  onPreview: (graph: Graph | null) => void;
  /** Put the proposed changes on the canvas for real. */
  onApply: (reply: AssistantReply) => void;
  onClose: () => void;
  fullScreen?: boolean;
}) {
  const { t, num } = useI18n();
  const still = useReducedMotion();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const nextId = useRef(items.reduce((m, x) => Math.max(m, x.id), 0) + 1);
  const box = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => { box.current?.focus({ preventScroll: true }); }, []);
  useEffect(() => { end.current?.scrollIntoView?.({ block: "end" }); }, [items, busy]);

  /** Marks the proposal still waiting (if any) as `state`, and takes it off the canvas. */
  const settle = (state: "applied" | "discarded", id?: number) => {
    setItems((cur) => cur.map((x) => (x.role === "assistant" && x.state === "proposed" && (id == null || x.id === id) ? { ...x, state } : x)));
    onPreview(null);
  };

  const send = async (raw: string) => {
    const content = raw.trim().slice(0, 4000);
    if (!content || busy) return;
    settle("discarded");
    const history: AssistantMessage[] = items
      .filter((x): x is Extract<ChatItem, { role: "user" | "assistant" }> => x.role === "user" || x.role === "assistant")
      .map((x) => ({ role: x.role, content: x.content }));
    const messages = [...history, { role: "user" as const, content }].slice(-MAX_MESSAGES);
    setItems((cur) => [...cur, { id: nextId.current++, role: "user", content }]);
    setText("");
    setBusy(true);
    try {
      const body: AssistantRequest = { messages, graph };
      const reply = await api<AssistantReply>(`/api/workflows/${projectId}/assistant`, { method: "POST", body: JSON.stringify(body) });
      const proposed = reply.ops.length > 0 && !!reply.graph_after;
      setItems((cur) => [...cur, { id: nextId.current++, role: "assistant", content: reply.reply, reply, state: proposed ? "proposed" : "none" }]);
      if (proposed) onPreview(reply.graph_after);
    } catch (e) {
      setItems((cur) => [...cur, { id: nextId.current++, role: "error",
        content: e instanceof ApiError ? e.message : "Something went wrong with the AI helper. Try again." }]);
    } finally {
      setBusy(false);
    }
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(text);
    }
  };

  return (
    <motion.aside aria-label={t("AI helper")}
      initial={still ? false : { opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 24 }}
      className={cn("flex flex-col bg-white",
        fullScreen ? "fixed inset-0 z-50" : "relative z-20 w-[380px] shrink-0 border-l border-neutral-200 shadow-[-12px_0_32px_-24px_rgb(14_37_69/0.35)]")}>
      <header className="flex items-center gap-2.5 border-b border-neutral-200 px-4 py-3">
        <span className="grid size-8 place-items-center rounded-lg bg-gradient-to-br from-brand-600 to-brand-950 text-white shadow-sm shadow-brand-900/30">
          <IconSparkles className="size-4" aria-hidden />
        </span>
        <div className="flex min-w-0 flex-1 flex-col">
          <h2 className="text-sm font-semibold text-neutral-900">{t("AI helper")}</h2>
          <p className="truncate text-[11px] text-neutral-500">{t("It suggests changes. Nothing is saved until you press Apply.")}</p>
        </div>
        <IconButton label={t("Close")} onClick={() => { settle("discarded"); onClose(); }}><IconX /></IconButton>
      </header>

      <div className="scroll-thin flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-4 py-4">
        {items.length === 0 && (
          <div className="flex flex-1 flex-col items-center justify-center gap-4 px-2 text-center">
            <div className="flex flex-col gap-1">
              <p className="text-sm font-semibold text-neutral-800">{t("What would you like to change?")}</p>
              <p className="text-[13px] leading-relaxed text-neutral-500">
                {t("Say it in your own words. The AI looks at your steps and suggests changes you can apply or throw away.")}
              </p>
            </div>
            <div className="flex flex-col items-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" onClick={() => void send(t(s))}
                  className="rounded-full border border-brand-200 bg-brand-50/70 px-3.5 py-1.5 text-[13px] font-semibold text-brand-700 transition hover:border-brand-400 hover:bg-brand-50">
                  {t(s)}
                </button>
              ))}
            </div>
          </div>
        )}

        {items.map((x) => x.role === "user" ? (
          <div key={x.id} className="flex justify-end">
            <p className="max-w-[85%] rounded-2xl rounded-br-md bg-brand-600 px-3.5 py-2 text-sm whitespace-pre-wrap text-white shadow-sm">{x.content}</p>
          </div>
        ) : x.role === "error" ? (
          <p key={x.id} role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-[13px] text-red-700">{t(x.content)}</p>
        ) : (
          <div key={x.id} className="flex flex-col gap-2">
            <p className="text-sm leading-relaxed whitespace-pre-wrap text-neutral-800">{t(x.content)}</p>
            {x.reply.ops.length > 0 && (
              <ProposedChanges item={x} graph={graph} nodeTypes={nodeTypes}
                onApply={() => { onApply(x.reply); settle("applied", x.id); }}
                onDiscard={() => settle("discarded", x.id)} />
            )}
            <span className="text-[11px] text-neutral-400" title={t("What this answer cost")}>{formatCost(x.reply.cost_usd, num)}</span>
          </div>
        ))}
        {busy && (
          <span role="status" className="inline-flex items-center gap-2 self-start rounded-full bg-neutral-100 px-3 py-1.5 text-xs font-medium text-neutral-600">
            <Spinner className="size-3 text-brand-600" />{t("Thinking…")}
          </span>
        )}
        <div ref={end} />
      </div>

      <form className="border-t border-neutral-200 p-3" onSubmit={(e) => { e.preventDefault(); void send(text); }}>
        <div className="flex items-end gap-2 rounded-xl border border-neutral-200 bg-white p-1.5 transition focus-within:border-brand-500 focus-within:ring-4 focus-within:ring-brand-500/15">
          <textarea ref={box} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown} rows={2} maxLength={4000}
            aria-label={t("Ask the AI helper")} placeholder={t("Ask for a change, like “make it cheaper”")}
            className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-neutral-400" />
          <IconButton label={t("Send")} type="submit" disabled={!text.trim() || busy}
            className="bg-brand-600 text-white hover:bg-brand-700 hover:text-white disabled:opacity-40">
            <IconArrowUp />
          </IconButton>
        </div>
        <p className="mt-1.5 px-1 text-[11px] text-neutral-400">{t("Enter sends. Shift+Enter starts a new line.")}</p>
      </form>
    </motion.aside>
  );
}

function ProposedChanges({ item, graph, nodeTypes, onApply, onDiscard }: {
  item: Extract<ChatItem, { role: "assistant" }>; graph: Graph; nodeTypes: NodeType[]; onApply: () => void; onDiscard: () => void;
}) {
  const { t, num } = useI18n();
  const lines = item.reply.ops.flatMap((op) => describeOp(op, graph, nodeTypes, t));
  const n = item.reply.problems.length;
  return (
    <section aria-label={t("Proposed changes")} className={cn("flex flex-col gap-2.5 rounded-xl border bg-white p-3 shadow-sm",
      item.state === "proposed" ? "border-brand-300 ring-4 ring-brand-500/10" : "border-neutral-200")}>
      <h3 className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t("Proposed changes")}</h3>
      <ul className="flex flex-col gap-1 text-[13px] text-neutral-800">
        {lines.map((l, i) => <li key={i} className="flex gap-2"><span aria-hidden className="text-brand-500">•</span>{l}</li>)}
      </ul>
      {n > 0 && (
        <p className="rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800">
          {n === 1 ? t("After this, 1 thing still needs fixing.") : t("After this, {n} things still need fixing.", { n: num(n) })}
        </p>
      )}
      {item.state === "proposed" ? (
        <div className="flex gap-2">
          <Button variant="primary" size="sm" onClick={onApply}><IconCheck />{t("Apply")}</Button>
          <Button size="sm" onClick={onDiscard}>{t("Discard")}</Button>
        </div>
      ) : (
        <p className="text-xs font-medium text-neutral-500">{item.state === "applied" ? t("Applied") : t("Not applied")}</p>
      )}
    </section>
  );
}
