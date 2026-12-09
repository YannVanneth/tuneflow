"use client";

import {
  IconArrowLeft,
  IconBolt,
  IconCpu,
  IconMessageChatbot,
  IconPlayerStop,
  IconSend,
  IconTrash,
} from "@tabler/icons-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Badge, Button, Card, EmptyState, PAGE, PageHeader, Spinner, useToast } from "@/components/kit";
import { money } from "@/components/runs/format";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { ModeCards } from "./mode-cards";
import type { ChatTurn, PlaygroundMode, PlaygroundStatus } from "./types";

function formatCountdown(seconds: number | null, num: (n: number | string) => string): string {
  if (seconds == null) return "";
  const clamped = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(clamped / 60);
  const secs = clamped % 60;
  return `${num(mins)}:${num(String(secs).padStart(2, "0"))}`;
}

export function PlaygroundView({ id }: { id: string }) {
  const { t, num } = useI18n();
  const { toast } = useToast();
  const [status, setStatus] = useState<PlaygroundStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState<PlaygroundMode | null>(null);
  const [stopping, setStopping] = useState(false);

  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [draft, setDraft] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const listEndRef = useRef<HTMLDivElement | null>(null);

  const loadStatus = useCallback(
    async (silent = false) => {
      if (!silent) {
        setLoading(true);
        setError(null);
      }
      try {
        const res = await api<PlaygroundStatus>(`/api/runs/${encodeURIComponent(id)}/playground`);
        setStatus(res);
        setSecondsLeft(res.session?.seconds_left ?? null);
      } catch (err) {
        if (!silent) {
          setError(
            err instanceof ApiError
              ? err.message
              : t("Could not load the chat playground. Please try again."),
          );
        }
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [id, t],
  );

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  // Poll while a session is starting or active on GPU so status, cost, and auto-stop stay fresh.
  const activeMode = status?.session?.mode ?? null;
  const activeState = status?.session?.status ?? null;
  useEffect(() => {
    if (!activeState) return;
    const ms = activeState === "starting" ? 3000 : activeMode === "gpu" ? 10_000 : 30_000;
    const timer = window.setInterval(() => {
      void loadStatus(true);
    }, ms);
    return () => window.clearInterval(timer);
  }, [activeMode, activeState, loadStatus]);

  // 1-second local countdown tick for GPU sessions.
  useEffect(() => {
    if (activeMode !== "gpu" || secondsLeft == null || secondsLeft <= 0) return;
    const timer = window.setInterval(() => {
      setSecondsLeft((prev) => (prev != null && prev > 0 ? prev - 1 : prev));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [activeMode, secondsLeft]);

  useEffect(() => {
    listEndRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages]);

  const handleStart = async (mode: PlaygroundMode) => {
    setStarting(mode);
    try {
      const res = await api<PlaygroundStatus>(
        `/api/runs/${encodeURIComponent(id)}/playground/start`,
        { method: "POST", body: JSON.stringify({ mode }) },
      );
      setStatus(res);
      setSecondsLeft(res.session?.seconds_left ?? null);
    } catch (err) {
      toast(
        err instanceof ApiError ? t(err.message) : t("Could not start chat. Please try again."),
        "err",
      );
      void loadStatus(true);
    } finally {
      setStarting(null);
    }
  };

  const handleStopSession = async () => {
    abortRef.current?.abort();
    setStopping(true);
    try {
      const res = await api<PlaygroundStatus>(
        `/api/runs/${encodeURIComponent(id)}/playground/stop`,
        { method: "POST" },
      );
      setStatus(res);
      setSecondsLeft(null);
    } catch (err) {
      toast(
        err instanceof ApiError ? t(err.message) : t("Could not stop chat. Please try again."),
        "err",
      );
    } finally {
      setStopping(false);
    }
  };

  const handleStopGenerating = () => {
    abortRef.current?.abort();
  };

  const handleSend = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const text = draft.trim();
    if (!text || streaming || status?.session?.status !== "ready") return;

    const userTurn: ChatTurn = { id: `u_${Date.now()}`, role: "user", content: text };
    const assistantId = `a_${Date.now() + 1}`;
    const nextHistory = [...messages, userTurn];
    setMessages([...nextHistory, { id: assistantId, role: "assistant", content: "" }]);
    setDraft("");
    setStreaming(true);

    const ctrl = new AbortController();
    abortRef.current = ctrl;

    try {
      const res = await fetch(`/api/runs/${encodeURIComponent(id)}/playground/chat`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({
          messages: nextHistory.map((m) => ({ role: m.role, content: m.content })),
        }),
        signal: ctrl.signal,
      });

      if (!res.ok) {
        let msg = t("Your AI could not reply right now. Please try again.");
        try {
          const data = (await res.json()) as { detail?: string };
          if (typeof data.detail === "string" && data.detail) msg = t(data.detail);
        } catch {
          // ignore
        }
        toast(msg, "err");
        setMessages((prev) => prev.filter((m) => m.id !== assistantId));
        return;
      }

      const reader = res.body?.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      const applyLine = (line: string) => {
        const trimmed = line.trim();
        if (!trimmed.startsWith("data:")) return;
        const raw = trimmed.slice(5).trim();
        if (!raw || raw === "[DONE]") return;
        try {
          const parsed = JSON.parse(raw) as { delta?: string; error?: string; done?: boolean };
          if (parsed.error) {
            toast(t(parsed.error), "err");
          } else if (parsed.delta) {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + parsed.delta } : m)),
            );
          }
        } catch {
          // ignore malformed event chunk
        }
      };

      if (reader) {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";
          for (const line of lines) applyLine(line);
        }
        if (buffer.trim()) applyLine(buffer);
      } else {
        const textBody = await res.text();
        for (const line of textBody.split("\n")) applyLine(line);
      }
    } catch (err) {
      if ((err as { name?: string })?.name !== "AbortError") {
        toast(t("Lost connection to your AI. Please try again."), "err");
      }
    } finally {
      abortRef.current = null;
      setStreaming(false);
    }
  };

  const backLink = (
    <Link
      href={`/runs/${encodeURIComponent(id)}`}
      className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-neutral-200 bg-white px-3.5 text-sm font-semibold text-neutral-700 hover:bg-neutral-50"
    >
      <IconArrowLeft className="size-4" />
      {t("Back to training")}
    </Link>
  );

  const session = status?.session ?? null;

  return (
    <div className={PAGE.list}>
      <PageHeader
        title={t("Chat with your AI")}
        description={
          status?.run_name
            ? t("Try out {name} right in your browser.", { name: status.run_name })
            : t("Try out your trained AI right in your browser.")
        }
        actions={backLink}
      />

      {loading ? (
        <Card className="flex items-center justify-center gap-2.5 p-10 text-sm text-neutral-500">
          <Spinner />
          <span>{t("Checking your AI…")}</span>
        </Card>
      ) : error ? (
        <Card className="flex flex-col items-start gap-3 p-6">
          <p className="text-sm text-red-700">{t(error)}</p>
          <Button type="button" variant="secondary" size="sm" onClick={() => void loadStatus()}>
            {t("Try again")}
          </Button>
        </Card>
      ) : !status || !status.run_ready ? (
        <EmptyState
          icon={<IconMessageChatbot className="size-6" />}
          title={t("Your AI is not ready to chat yet")}
          actions={backLink}
        >
          {t("You can chat with this AI once training is finished.")}
        </EmptyState>
      ) : !session ? (
        <ModeCards status={status} starting={starting} onStart={(m) => void handleStart(m)} />
      ) : (
        <div className="flex flex-col gap-4">
          {/* Active session status bar */}
          <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="grid size-8 shrink-0 place-items-center rounded-xl border border-brand-500/20 bg-brand-50 text-brand-600">
                {session.mode === "gpu" ? <IconBolt className="size-4" /> : <IconCpu className="size-4" />}
              </span>
              <div className="flex flex-col">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-neutral-900">
                    {session.mode === "gpu" ? t("Fast chat (GPU)") : t("Free chat")}
                  </span>
                  <Badge
                    className={cn(
                      session.status === "ready"
                        ? "bg-emerald-500/10 text-emerald-700"
                        : "bg-sky-500/10 text-sky-700",
                    )}
                  >
                    {session.status === "ready" ? t("Ready") : t("Starting")}
                  </Badge>
                </div>
                {session.mode === "gpu" && (
                  <p className="text-xs text-neutral-500 tabular-nums">
                    {t("{time} left", { time: formatCountdown(secondsLeft, num) })} ·{" "}
                    {t("{spent} spent of {cap} limit", {
                      spent: money(session.spent_usd, num),
                      cap: money(session.max_cost_usd, num),
                    })}
                  </p>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {messages.length > 0 && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={streaming}
                  onClick={() => setMessages([])}
                >
                  <IconTrash className="size-4" />
                  {t("Clear chat")}
                </Button>
              )}
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="text-red-600 hover:bg-red-50"
                loading={stopping}
                onClick={() => void handleStopSession()}
              >
                <IconPlayerStop className="size-4" />
                {t("Stop chat")}
              </Button>
            </div>
          </Card>

          {/* Starting banner or chat window */}
          {session.status === "starting" ? (
            <Card className="flex flex-col items-center justify-center gap-3 p-10 text-center">
              <Spinner className="size-6 text-brand-600" />
              <p role="status" className="text-sm font-semibold text-neutral-900">
                {t("Getting your AI ready… about 1 minute")}
              </p>
              <p className="max-w-md text-xs text-neutral-500">
                {t("Your AI is starting up on the rented computer. You can stop at any time.")}
              </p>
            </Card>
          ) : (
            <Card className="flex flex-col gap-4 p-4 sm:p-5">
              <div
                aria-label={t("Conversation")}
                className="flex min-h-[280px] max-h-[520px] flex-col gap-3 overflow-y-auto pr-1"
              >
                {messages.length === 0 ? (
                  <div className="flex flex-1 flex-col items-center justify-center gap-2 py-12 text-center">
                    <IconMessageChatbot className="size-7 text-brand-500" />
                    <p className="text-sm font-medium text-neutral-700">
                      {t("Say hello to your trained AI")}
                    </p>
                    <p className="text-xs text-neutral-500">
                      {t("Type a message below to see how it replies.")}
                    </p>
                  </div>
                ) : (
                  messages.map((msg) => (
                    <div
                      key={msg.id}
                      className={cn(
                        "flex w-full",
                        msg.role === "user" ? "justify-end" : "justify-start",
                      )}
                    >
                      <div
                        className={cn(
                          "max-w-[82%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere]",
                          msg.role === "user"
                            ? "bg-brand-600 text-white"
                            : "border border-neutral-200 bg-neutral-50 text-neutral-900",
                        )}
                      >
                        {msg.content || (streaming ? t("Thinking…") : "")}
                      </div>
                    </div>
                  ))
                )}
                <div ref={listEndRef} />
              </div>

              <form onSubmit={(e) => void handleSend(e)} className="flex items-end gap-2 border-t border-neutral-200 pt-3">
                <textarea
                  rows={2}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      void handleSend();
                    }
                  }}
                  placeholder={t("Ask your AI something…")}
                  disabled={streaming}
                  className="min-h-[44px] flex-1 resize-none rounded-xl border border-neutral-200 bg-white px-3.5 py-2.5 text-sm text-neutral-900 placeholder:text-neutral-400 focus:border-brand-500 focus:ring-4 focus:ring-brand-500/15 focus:outline-none disabled:bg-neutral-50"
                />
                {streaming ? (
                  <Button type="button" variant="secondary" onClick={handleStopGenerating}>
                    <IconPlayerStop className="size-4" />
                    {t("Stop")}
                  </Button>
                ) : (
                  <Button type="submit" variant="primary" disabled={!draft.trim()}>
                    <IconSend className="size-4" />
                    {t("Send")}
                  </Button>
                )}
              </form>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
