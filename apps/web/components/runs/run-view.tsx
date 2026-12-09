"use client";

// The page people watch while money is being spent: where the run is, how long is left, what it has cost so far,
// and a way to stop it. When it ends: the result, or a calm plain-words reason. Jargon waits behind
// "Show technical details".

import {
  IconAlertTriangle, IconArrowLeft, IconChevronDown, IconCloudUpload, IconColumns2, IconCpu, IconDownload,
  IconExternalLink, IconInfoCircle, IconMessageChatbot, IconPlayerStop, IconRefresh, IconWifiOff,
} from "@tabler/icons-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { useState } from "react";
import { Button, Card, Modal, PAGE, Progress, Spinner, SubHead } from "@/components/kit";
import { RomduolCorner } from "@/components/romduol";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Decision, RunDetail, RunEventOut } from "@/lib/runs-types";
import { useSession } from "@/lib/session";
import { LinkButton, SpendMeter, StatusBadge } from "./bits";
import { etaInWords, fileSize, isFinal, money } from "./format";
import { LossChart } from "./loss-chart";
import { PhaseTimeline } from "./phase-timeline";
import { DemoBanner } from "./demo-banner";
import { RunLocallyCard } from "./run-locally-card";
import { useRun } from "./use-run";
import { useRunLimits } from "./use-run-limits";

const enter = { initial: { opacity: 0, y: 14, scale: 0.98 }, animate: { opacity: 1, y: 0, scale: 1 } };

function Label({ children }: { children: React.ReactNode }) {
  return <p className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{children}</p>;
}

function StopTraining({ run, onStopped }: { run: RunDetail; onStopped: (r: RunDetail) => void }) {
  const { t, num } = useI18n();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const stop = async () => {
    setBusy(true);
    setError(null);
    try {
      onStopped(await api<RunDetail>(`/api/runs/${run.id}/cancel`, { method: "POST" }));
      setOpen(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("Stopping did not work. Please try again."));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Button variant="secondary" className="text-red-600 hover:bg-red-50" onClick={() => { setError(null); setOpen(true); }}>
        <IconPlayerStop />{t("Stop training")}
      </Button>
      <Modal open={open} onClose={() => !busy && setOpen(false)} title={t("Stop this training?")}>
        <div className="flex flex-col gap-4 text-sm text-neutral-600">
          <p>{t("The rented computer will be switched off right away, so nothing more will be charged.")}</p>
          <p>{t("So far it has cost {spent}. Your AI will not be finished, and this can't be undone.", { spent: money(run.spent_usd, num) })}</p>
          {error && <p role="alert" className="text-red-600">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setOpen(false)} disabled={busy}>{t("Keep training")}</Button>
            <Button variant="primary" className="bg-red-600 shadow-red-900/30 hover:bg-red-700" onClick={stop} loading={busy}>
              {t("Stop training")}
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}

/** While it runs: progress and time left, money spent against the limit, the computer and its price, and Stop. */
function LiveCard({ run, onStopped }: { run: RunDetail; onStopped: (r: RunDetail) => void }) {
  const { t, num } = useI18n();
  const pct = run.progress == null ? null : Math.round(run.progress * 100);
  const eta = etaInWords(run.eta_seconds, t, num);
  return (
    <Card className="flex flex-col gap-5 p-5">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-1">
          <motion.span key={pct ?? "none"} initial={{ opacity: 0.4 }} animate={{ opacity: 1 }}
            className="text-4xl font-semibold tracking-tight text-neutral-900 tabular-nums">
            {pct == null ? "—" : `${num(pct)}%`}
          </motion.span>
          <span className="text-sm font-medium text-neutral-600">
            {eta ?? (run.status === "queued" || run.status === "provisioning" || run.status === "preempted"
              ? t("Working out how long this takes…") : t("Almost there — finishing this step…"))}
          </span>
        </div>
        <div role="progressbar" aria-label={t("Progress")} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct ?? undefined}>
          <Progress value={run.progress} className="h-3 [&>div]:bg-gradient-to-r [&>div]:from-brand-500 [&>div]:to-sky-400" />
        </div>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-2 rounded-xl border border-neutral-200 bg-neutral-50/60 p-3.5">
          <Label>{t("Spent so far")}</Label>
          <SpendMeter spent={run.spent_usd} cap={run.cost_cap_usd} suffix="{spent} of {cap} limit" />
          <p className="text-xs text-neutral-500">{t("It stops by itself before going over the limit.")}</p>
        </div>
        <div className="flex min-w-0 flex-col gap-2 rounded-xl border border-neutral-200 bg-neutral-50/60 p-3.5">
          <Label>{t("Rented computer")}</Label>
          {run.gpu_name ? (
            <>
              <p className="flex min-w-0 items-center gap-1.5 text-sm font-semibold text-neutral-900"><IconCpu className="size-4 shrink-0 text-brand-600" /><span className="truncate" title={run.gpu_name}>{run.gpu_name}</span></p>
              {run.dph_usd != null && <p className="text-xs tabular-nums text-neutral-500">{t("{price} an hour", { price: money(run.dph_usd, num) })}</p>}
            </>
          ) : (
            <p className="flex items-center gap-2 text-sm text-neutral-500"><Spinner className="size-3.5 text-brand-500" />{t("Choosing the cheapest computer that fits…")}</p>
          )}
        </div>
      </div>
      {run.can_cancel && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-4">
          <p className="text-xs text-neutral-500">{t("You only pay while the computer is rented. You can stop at any time.")}</p>
          <StopTraining run={run} onStopped={onStopped} />
        </div>
      )}
    </Card>
  );
}

function ResultTile({ icon, title, children, href, tip }: { icon: React.ReactNode; title: string; children: React.ReactNode; href?: string; tip?: string }) {
  const body = (
    <>
      <span className="grid size-9 shrink-0 place-items-center rounded-xl border border-brand-500/20 bg-brand-50 text-brand-600 [&_svg]:size-[18px]">{icon}</span>
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="flex items-center gap-1 text-sm font-semibold text-neutral-900">
          {title}{href && <IconExternalLink className="size-3.5 text-neutral-400" />}
        </span>
        <span className="truncate text-xs text-neutral-500" title={tip}>{children}</span>
      </span>
    </>
  );
  const cls = "flex min-w-0 items-start gap-3 rounded-xl border border-neutral-200 bg-white p-3.5 transition-colors";
  return href
    ? <a href={href} target="_blank" rel="noreferrer" className={cn(cls, "hover:border-brand-300 hover:bg-brand-50/40")}>{body}</a>
    : <div className={cls}>{body}</div>;
}

/** What a skipped part (RunDetail.skipped) means for the person, in plain words. */
const SKIPPED_NOTES: Record<string, string> = {
  merge: "Your AI was saved, but the file for running it on your own computer could not be made.",
  export_gguf: "Your AI was saved, but the file for running it on your own computer could not be made.",
  evaluate: "The quality check could not run.",
  compare: "The before/after answers could not be made.",
};
const SKIPPED_OTHER = "One extra part could not be made.";

export function skippedNotes(skipped: string[]): string[] {
  return [...new Set(skipped.map((s) => SKIPPED_NOTES[s] ?? SKIPPED_OTHER))];
}

const isLink = (uri: string) => /^https?:\/\//i.test(uri);

/** The finished run: only results people can open or download. A file left on the rented computer (e.g.
 *  "/workspace/out/...") is gone once it is switched off, so it never gets a tile. */
export function ReadyCard({ run }: { run: RunDetail }) {
  const { t, num } = useI18n();
  const gguf = run.artifacts.find((a) => a.kind === "gguf" && isLink(a.uri));
  const notes = skippedNotes(run.skipped ?? []);
  return (
    <Card className="relative flex flex-col gap-4 overflow-hidden p-5">
      <RomduolCorner className="pointer-events-none absolute -top-2 -right-2 w-32 opacity-90" />
      <div className="flex flex-col gap-1 pr-20">
        <h2 className="text-lg font-semibold tracking-tight text-neutral-900">{t("Your AI is ready")}</h2>
        <p className="text-sm text-neutral-600">
          {t("It cost {spent} in total, and the rented computer has been switched off.", { spent: money(run.spent_usd, num) })}
        </p>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {run.hf_repo && (
          <ResultTile icon={<IconCloudUpload />} title={t("Saved to Hugging Face")} href={`https://huggingface.co/${run.hf_repo}`} tip={run.hf_repo}>
            {run.hf_repo}
          </ResultTile>
        )}
        {gguf && (
          <ResultTile icon={<IconDownload />} title={t("File for your own computer")} href={gguf.uri}>
            {gguf.size_bytes != null ? fileSize(gguf.size_bytes, num) : t("Size not known yet")}
          </ResultTile>
        )}
      </div>
      {notes.length > 0 && (
        <div role="note" className="flex items-start gap-2.5 rounded-xl border border-neutral-200 bg-neutral-50 px-3.5 py-3 text-[13px] text-neutral-600">
          <IconInfoCircle className="mt-0.5 size-4 shrink-0 text-neutral-400" />
          <ul className="flex flex-col gap-1">{notes.map((n) => <li key={n}>{t(n)}</li>)}</ul>
        </div>
      )}
    </Card>
  );
}

/** Once it's ready: where it was saved, and training again from the same project. Only what exists today. */
function WhatNext({ run }: { run: RunDetail }) {
  const { t } = useI18n();
  const gguf = run.artifacts.find((a) => a.kind === "gguf" && isLink(a.uri));
  const again = run.project_id ? `/projects/${run.project_id}` : "/projects/new";
  const link = "font-semibold text-brand-700 underline-offset-2 hover:underline [overflow-wrap:anywhere]";
  return (
    <Card glow={false} className="p-0">
      <section aria-labelledby="what-next" className="flex flex-col gap-3 p-5">
        <h2 id="what-next" className="text-base font-semibold text-neutral-900">{t("What next")}</h2>
        <div className="flex items-start gap-2.5 text-sm text-neutral-600">
          <IconCloudUpload className="mt-0.5 size-4 shrink-0 text-brand-600" />
          <p className="min-w-0">
            {run.hf_repo ? (
              <>{t("Saved to Hugging Face:")}{" "}
                <a href={`https://huggingface.co/${run.hf_repo}`} target="_blank" rel="noreferrer" className={link}>{run.hf_repo}</a></>
            ) : gguf ? (
              <>{t("Saved as a file for your own computer:")}{" "}
                <a href={gguf.uri} target="_blank" rel="noreferrer" className={link}>{t("Download it")}</a></>
            ) : t("It was not saved anywhere outside this app. Add a saving step to the project to keep the next one.")}
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-3">
          <p className="text-xs text-neutral-500">
            {t("Try chatting with your trained AI right in the browser, for free or on a fast GPU.")}
          </p>
          <LinkButton href={`/runs/${run.id}/chat`} variant="primary">
            <IconMessageChatbot />{t("Chat with it")}
          </LinkButton>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-3">
          <p className="text-xs text-neutral-500">{t("Change the examples or the steps, then train again. You see the price first.")}</p>
          <div className="flex flex-wrap items-center gap-2">
            <LinkButton href={`/runs/${run.id}/compare`} variant="secondary"><IconColumns2 />{t("Compare answers")}</LinkButton>
            <LinkButton href={again} variant="secondary"><IconRefresh />{t("Train again")}</LinkButton>
          </div>
        </div>
      </section>
    </Card>
  );
}

/** Where to go to try again: the project the training came from, else a new project (never the simple form). */
export function tryAgainLink(run: Pick<RunDetail, "project_id">): { href: string; label: string } {
  return run.project_id
    ? { href: `/projects/${run.project_id}`, label: "Open the project to try again" }
    : { href: "/projects/new", label: "Start a new project" };
}

function EndedCard({ run }: { run: RunDetail }) {
  const { t, num } = useI18n();
  const failed = run.status === "failed";
  const again = tryAgainLink(run);
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex items-start gap-3">
        <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl border [&_svg]:size-5",
          failed ? "border-amber-500/25 bg-amber-50 text-amber-600" : "border-neutral-200 bg-neutral-50 text-neutral-500")}>
          {failed ? <IconAlertTriangle /> : <IconPlayerStop />}
        </span>
        <div className="flex min-w-0 flex-col gap-1">
          <h2 className="text-base font-semibold text-neutral-900">
            {failed ? t(run.failure?.title ?? "This training didn't finish") : t("Training stopped")}
          </h2>
          {failed && run.failure?.message && <p className="text-sm leading-relaxed text-neutral-600">{t(run.failure.message)}</p>}
          <p className="text-sm text-neutral-500">
            {t("It cost {spent}. The rented computer has been switched off, so nothing more will be charged.", { spent: money(run.spent_usd, num) })}
          </p>
        </div>
      </div>
      <div className="flex justify-end border-t border-neutral-200 pt-4">
        <LinkButton href={again.href} variant={failed ? "primary" : "secondary"}><IconRefresh />{t(again.label)}</LinkButton>
      </div>
    </Card>
  );
}

/** One line of the technical log. `data` is the runner event as the API stores it (events.schema.json). */
export function eventLine(e: RunEventOut): { text: string; tone: "info" | "warn" | "error" | "muted" } | null {
  const d = e.data as Record<string, unknown>;
  switch (e.kind) {
    case "log": {
      const level = String(d.level ?? "info");
      return { text: String(d.line ?? ""), tone: level === "error" ? "error" : level === "warning" ? "warn" : "info" };
    }
    case "status": return { text: `→ ${String(d.status ?? "")}${d.message ? `: ${String(d.message)}` : ""}`, tone: "muted" };
    case "failure": return { text: [String(d.code ?? "failure"), d.detail ? String(d.detail) : ""].filter(Boolean).join(": "), tone: "error" };
    case "artifact": return { text: `artifact ${String(d.artifact_kind ?? "")} ${String(d.uri ?? "")}`, tone: "muted" };
    default: return null;
  }
}

/** What Autopilot chose for this training (its stored decision), for people who know the technical side. */
function AutopilotChoices({ decision }: { decision: Decision }) {
  const { t, num } = useI18n();
  const facts: [string, string][] = [
    ["Model", decision.model_id], ["Method", decision.method], ["Passes", num(decision.epochs)],
    ["Learning rate", String(decision.learning_rate)], ["Rank", num(decision.lora_r)],
    ["Sequence length", num(decision.max_seq_len)],
  ];
  return (
    <section aria-label={t("What Autopilot chose")} className="flex flex-col gap-2">
      <SubHead>{t("What Autopilot chose")}</SubHead>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs sm:grid-cols-3">
        {facts.map(([k, v]) => (
          <div key={k} className="flex min-w-0 flex-col">
            <dt className="text-neutral-500">{t(k)}</dt>
            <dd className="truncate font-mono text-neutral-800" title={v ?? undefined}>{v}</dd>
          </div>
        ))}
      </dl>
      {decision.explanations.length > 0 && (
        <ul className="flex list-disc flex-col gap-1 pl-4 text-xs text-neutral-600">
          {decision.explanations.map((e) => <li key={e}>{t(e)}</li>)}
        </ul>
      )}
      {decision.stepped_down.length > 0 && (
        <>
          <p className="text-xs font-semibold text-neutral-700">{t("Changed to fit your budget:")}</p>
          <ul className="flex list-disc flex-col gap-1 pl-4 text-xs text-neutral-600">
            {decision.stepped_down.map((e) => <li key={e}>{t(e)}</li>)}
          </ul>
        </>
      )}
    </section>
  );
}

function TechnicalDetails({ run, events, isAdmin }: { run: RunDetail; events: RunEventOut[]; isAdmin: boolean }) {
  const { t, lang } = useI18n();
  const still = useReducedMotion();
  const [open, setOpen] = useState(false);
  const lines = events.map((e) => ({ e, l: eventLine(e) })).filter((x) => x.l && x.l.text.trim());
  const facts: [string, string | null][] = [
    ["Stage", run.stage], ["Effort", run.effort], ["Model", run.model_id], ["Training file", run.dataset_name],
    ["GPU", run.gpu_name], ["Run ID", run.id],
  ];
  return (
    <Card glow={false} className="p-0">
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-3 rounded-[15px] px-5 py-3.5 text-left text-sm font-semibold text-neutral-700 hover:bg-neutral-50">
        {open ? t("Hide technical details") : t("Show technical details")}
        <IconChevronDown className={cn("size-4 text-neutral-400 transition-transform", open && "rotate-180")} />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={still ? false : { height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden">
            <div className="flex flex-col gap-4 px-5 pb-5">
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 border-t border-neutral-200 pt-4 text-xs sm:grid-cols-3">
                {facts.filter(([, v]) => v).map(([k, v]) => (
                  <div key={k} className="flex min-w-0 flex-col">
                    <dt className="text-neutral-500">{t(k)}</dt>
                    <dd className="truncate font-mono text-neutral-800" title={v ?? undefined}>{v}</dd>
                  </div>
                ))}
              </dl>
              {run.decision && <AutopilotChoices decision={run.decision} />}
              <SubHead>{t("Learning curve")}</SubHead>
              <LossChart metrics={run.metrics} />
              {isAdmin && run.failure?.detail && (
                <>
                  <SubHead>{t("Error detail (admins only)")}</SubHead>
                  <pre className="overflow-x-auto rounded-xl border border-red-200 bg-red-50/60 p-3 font-mono text-xs whitespace-pre-wrap text-red-800">
                    {run.failure.detail}
                  </pre>
                </>
              )}
              <SubHead>{t("Log")}</SubHead>
              {lines.length === 0 ? (
                <p className="text-xs text-neutral-500">{t("No log lines yet.")}</p>
              ) : (
                <ol className="scroll-thin max-h-72 overflow-y-auto rounded-xl bg-neutral-950 p-3 font-mono text-[11.5px] leading-relaxed text-neutral-200">
                  {lines.map(({ e, l }) => (
                    <li key={e.seq} className="flex gap-3">
                      <span className="shrink-0 text-neutral-500 tabular-nums">
                        {new Date(e.ts).toLocaleTimeString(lang === "km" ? "km-KH" : "en-GB", { hour12: false })}
                      </span>
                      <span className={cn("break-all", l!.tone === "warn" && "text-amber-300", l!.tone === "error" && "text-red-300",
                        l!.tone === "muted" && "text-sky-300")}>{l!.text}</span>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </Card>
  );
}

export function RunView({ id }: { id: string }) {
  const { t, num } = useI18n();
  const { user } = useSession();
  const still = useReducedMotion();
  const { run, events, error, replace } = useRun(id);
  const limits = useRunLimits();

  if (!run) {
    return (
      <div className={PAGE.list}>
        {error
          ? <p role="alert" className="text-sm text-red-600">{t(error)}</p>
          : <div className="grid place-items-center py-16 text-brand-600"><Spinner /></div>}
      </div>
    );
  }

  const final = isFinal(run.status);
  const subtitle = [run.owner_name, t(run.model_label), run.dataset_name].filter(Boolean).join(" · ");
  const fx = (i: number) => (still ? {} : { ...enter, transition: { delay: i * 0.06, duration: 0.3 } });

  return (
    <div className={PAGE.list}>
      <header className="flex flex-col gap-3">
        <LinkButton href="/runs" variant="ghost" className="-ml-2 h-8 self-start px-2 text-xs"><IconArrowLeft />{t("All trainings")}</LinkButton>
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
          <h1 className="min-w-0 text-xl font-semibold tracking-tight text-neutral-900 [overflow-wrap:anywhere]">{run.name}</h1>
          <StatusBadge status={run.status} />
        </div>
        <p className="text-sm text-neutral-500 [overflow-wrap:anywhere]">{subtitle}</p>
        {run.project_id && run.project_name && (
          <p className="text-sm text-neutral-600 [overflow-wrap:anywhere]">
            {t("Started from project")}{" "}
            <Link href={`/projects/${run.project_id}`} className="font-semibold text-brand-700 underline-offset-2 hover:underline">
              {run.project_name}
            </Link>
          </p>
        )}
        <DemoBanner on={limits?.demo_gpu} />
        {error && (
          <p role="status" className="flex items-center gap-2 text-xs text-amber-700">
            <IconWifiOff className="size-3.5" />{t("Can't reach the server right now. Trying again…")}
          </p>
        )}
      </header>
      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="flex min-w-0 flex-col gap-5">
          <motion.div {...fx(0)}>
            {!final ? <LiveCard run={run} onStopped={replace} /> : run.status === "ready" ? <ReadyCard run={run} /> : <EndedCard run={run} />}
          </motion.div>
          {run.status === "ready" && (
            <motion.div {...fx(1)} className="flex flex-col gap-5">
              <WhatNext run={run} />
              <RunLocallyCard run={run} />
            </motion.div>
          )}
          <motion.div {...fx(1)}>
            <TechnicalDetails run={run} events={events} isAdmin={user.role === "admin"} />
          </motion.div>
        </div>
        <motion.aside {...fx(2)} aria-label={t("Steps")} className="min-w-0 lg:sticky lg:top-6">
          <Card className="flex flex-col gap-3">
            <Label>{t("Steps")}</Label>
            {(run.preemption_count ?? 0) > 0 && (
              <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                {t("The computer was taken back; continuing on another one (attempt {attempt} of {max})", {
                  attempt: num(run.preemption_count!),
                  max: num(run.max_preemptions ?? 3),
                })}
              </p>
            )}
            <PhaseTimeline status={run.status} stage={run.stage} />
          </Card>
        </motion.aside>
      </div>
    </div>
  );
}
