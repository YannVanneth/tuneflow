"use client";

// Start a new training: five numbered steps (file, brain, effort, where to save, budget) above a sticky bar that
// always shows the price in dollars. The brain starts on Auto: Autopilot picks one that fits the file and the
// spending limit (the same decision POST /api/runs stores), and its reasons show with the price.
//
// always shows the price in dollars. Saving is required: the rented computer is wiped at the end, so a training with
// nowhere to save would be lost. Start opens a confirm dialog; confirming sends POST /api/runs and opens the run page.

import {
  IconArrowRight, IconBolt, IconBrain, IconChevronDown, IconCloudOff, IconCpu, IconFeather, IconRocket, IconScale, IconSparkles, IconTarget,
} from "@tabler/icons-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useContext, useEffect, useRef, useState } from "react";
import { Badge, Button, Field, Input, KmSub, Modal, Spinner, Switch } from "@/components/kit";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { parseDollars } from "@/lib/money";
import { SessionCtx } from "@/lib/session";
import type { GroupStatus } from "@/lib/types";
import { AUTO, type DatasetOut, type Effort, type Estimate, type ModelCard, type NewRun, type RunDetail } from "@/lib/runs-types";
import { DemoBanner } from "@/components/runs/demo-banner";
import { useRunLimits } from "@/components/runs/use-run-limits";
import { formatDuration, formatUsd } from "./cost";
import { CostBar } from "./cost-bar";
import { ChoiceCard, FileDrop, type FileState, Step } from "./parts";
import { uploadDataset } from "./upload";

/** Shown until GET /api/runs/limits answers: the shipped default of "the most one training may spend". The API
 *  still enforces the real team limit when the run is started. */
const FALLBACK_RUN_LIMIT = 5;
const MAX_FILE_BYTES = 200 * 1024 * 1024;
const ESTIMATE_DELAY_MS = 400;
const HF_REPO = /^[A-Za-z0-9][\w.-]*\/[A-Za-z0-9][\w.-]*$/;
/** The Hugging Face owner from the last training started in this browser, to suggest "owner/name" with no API call. */
export const HF_OWNER_KEY = "tf:hf-owner";

/** "Support FAQ v2" -> "support-faq-v2": a name Hugging Face accepts. */
export function repoName(name: string): string {
  return name.toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^[^a-z0-9]+|[-._]+$/g, "").slice(0, 96);
}

function savedOwner(): string {
  try { return localStorage.getItem(HF_OWNER_KEY) ?? ""; } catch { return ""; }
}

const EFFORTS: { id: Effort; title: string; hint: string; icon: React.ReactNode }[] = [
  { id: "quick", title: "Quick", hint: "A short first try. The cheapest and fastest.", icon: <IconBolt /> },
  { id: "standard", title: "Standard", hint: "Right for most files. A good balance of cost and quality.", icon: <IconScale /> },
  { id: "thorough", title: "Thorough", hint: "Learns most carefully. Costs more and takes longer.", icon: <IconTarget /> },
];
const MODEL_ICONS = [<IconFeather key="s" />, <IconBrain key="m" />, <IconCpu key="l" />];

type ModelEstimate = { estimate?: Estimate; error?: string };

/** `datasetId` (from /runs/new?dataset=<id>, e.g. after making examples from files) starts with that file chosen. */
export function NewRunForm({ datasetId: initialDatasetId }: { datasetId?: string | null } = {}) {
  const { t, num } = useI18n();
  const router = useRouter();
  const usd = (n: number) => formatUsd(n, num);

  const [models, setModels] = useState<ModelCard[] | null>(null);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [file, setFile] = useState<FileState>({ kind: "empty" });
  const [modelId, setModelId] = useState<string>(AUTO);
  const [effort, setEffort] = useState<Effort>("standard");
  const [teamLimit, setTeamLimit] = useState<number | null>(null);
  const [maxSpend, setMaxSpend] = useState(String(FALLBACK_RUN_LIMIT));
  const role = useContext(SessionCtx)?.user.role;
  const [hfTyped, setHfTyped] = useState<string | null>(null);
  const [hfOwner, setHfOwner] = useState("");
  /** null until GET /api/settings/status answers (or if it can't): then the API's own check on Start still applies. */
  const [hfConnected, setHfConnected] = useState<boolean | null>(null);
  const [estimates, setEstimates] = useState<Record<string, ModelEstimate>>({});
  const [estimating, setEstimating] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [name, setName] = useState("");
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [allowInterruptible, setAllowInterruptible] = useState(false);
  const round = useRef(0);

  useEffect(() => { setHfOwner(savedOwner()); }, []);
  useEffect(() => {
    if (!initialDatasetId) return;
    let live = true;
    api<DatasetOut>(`/api/datasets/${encodeURIComponent(initialDatasetId)}`)
      .then((dataset) => {
        if (!live) return;
        setFile({ kind: "ready", dataset });
        setName(dataset.filename.replace(/\.jsonl$/i, ""));
      })
      .catch((e) => live && setFile({ kind: "error", message: e instanceof ApiError ? t(e.message) : t("Something went wrong. Please try again.") }));
    return () => { live = false; };
  }, [initialDatasetId, t]);
  useEffect(() => {
    let live = true;
    api<GroupStatus>("/api/settings/status").then((st) => live && setHfConnected(st.huggingface !== false)).catch(() => {});
    return () => { live = false; };
  }, []);

  useEffect(() => {
    api<ModelCard[]>("/api/models")
      .then((ms) => setModels(ms))
      .catch((e) => setModelsError(e instanceof ApiError ? e.message : t("Something went wrong. Please try again.")));
  }, [t]);

  // The team's limit for one training and the budget left, for everyone (members can't read the settings).
  // The default never goes above what is left this month, so a fresh form never starts over budget.
  const limits = useRunLimits();
  useEffect(() => {
    const team = Number(limits?.run_max_spend_usd);
    if (!Number.isFinite(team) || team <= 0) return;
    setTeamLimit(team);
    const left = Number(limits?.remaining_budget_usd);
    const start = Number.isFinite(left) && left > 0 ? Math.min(team, left) : team;
    setMaxSpend(String(Math.floor(start * 100) / 100));
  }, [limits]);

  const datasetId = file.kind === "ready" ? file.dataset.id : null;

  const spend = parseDollars(maxSpend);
  const spendValue = spend.ok && spend.value != null && spend.value > 0 ? spend.value : null;

  // Price every brain for this file and effort (debounced), so each card can show its own cost. Auto is priced
  // within the spending limit, since Autopilot fits its choice to it.
  useEffect(() => {
    if (!datasetId || !models?.length) { setEstimates({}); setEstimating(false); return; }
    const mine = ++round.current;
    setEstimating(true);
    const timer = setTimeout(async () => {
      const ids = [AUTO, ...models.map((m) => m.id)];
      const results = await Promise.all(ids.map(async (id): Promise<[string, ModelEstimate]> => {
        const body = {
          dataset_id: datasetId, model_id: id, effort,
          ...(id === AUTO && spendValue != null ? { max_spend_usd: spendValue } : {}),
          ...(allowInterruptible ? { advanced: { allow_interruptible: true } } : {}),
        };
        try {
          const estimate = await api<Estimate>("/api/runs/estimate", { method: "POST", body: JSON.stringify(body) });
          return [id, { estimate }];
        } catch (e) {
          return [id, { error: e instanceof ApiError ? e.message : t("Something went wrong. Please try again.") }];
        }
      }));
      if (mine !== round.current) return;
      setEstimates(Object.fromEntries(results));
      setEstimating(false);
    }, ESTIMATE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [datasetId, models, effort, spendValue, allowInterruptible, t]);

  const onFile = async (f: File) => {
    if (!f.name.toLowerCase().endsWith(".jsonl")) {
      return setFile({ kind: "error", message: t("Please choose a .jsonl training file. Each line holds one example conversation.") });
    }
    if (f.size > MAX_FILE_BYTES) return setFile({ kind: "error", message: t("This file is bigger than 200 MB. Please use a smaller file.") });
    setFile({ kind: "uploading", name: f.name, progress: 0 });
    try {
      const dataset = await uploadDataset(f, (p) => setFile((s) => (s.kind === "uploading" ? { ...s, progress: p } : s)));
      setFile({ kind: "ready", dataset });
      setName(dataset.filename.replace(/\.jsonl$/i, ""));
    } catch (e) {
      setFile({ kind: "error", message: e instanceof ApiError ? e.message : t("Something went wrong. Please try again.") });
    }
  };

  // Until the person types their own, suggest owner/name from the last owner used and the training's name.
  const suggestion = hfOwner && repoName(name) ? `${hfOwner}/${repoName(name)}` : "";
  const hfRepo = (hfTyped ?? suggestion).trim();
  const hfError = hfRepo && !HF_REPO.test(hfRepo) ? t("Write it as owner/name, for example my-team/support-bot.") : null;
  const saveProblem = hfConnected === false ? t("Saving is not set up yet. Ask your admin to connect Hugging Face in Settings.")
    : hfError;
  const saveWait = !hfRepo ? t("Write where to save your trained AI, for example my-team/support-bot.") : null;
  const current = estimates[modelId];
  const model = models?.find((m) => m.id === modelId);
  const decided = models?.find((m) => m.id === current?.estimate?.decision?.model_id);
  const brainLabel = modelId === AUTO ? (decided ? t("Auto: {label}", { label: t(decided.label) }) : t("Auto")) : model ? t(model.label) : "";
  const effortTitle = EFFORTS.find((x) => x.id === effort)?.title ?? "";

  const start = async () => {
    if (!datasetId || spendValue == null || !hfRepo || saveProblem) return;
    setStarting(true);
    setStartError(null);
    const body: NewRun = {
      name: name.trim() || t("My training"), dataset_id: datasetId, model_id: modelId, effort,
      max_spend_usd: spendValue, hf_repo: hfRepo,
      ...(allowInterruptible ? { advanced: { allow_interruptible: true } } : {}),
    };
    try {
      const run = await api<RunDetail>("/api/runs", { method: "POST", body: JSON.stringify(body) });
      try { localStorage.setItem(HF_OWNER_KEY, hfRepo.split("/")[0]); } catch { /* private mode: no suggestion next time */ }
      router.push(`/runs/${run.id}`);
    } catch (e) {
      setStartError(e instanceof ApiError ? e.message : t("Something went wrong. Please try again."));
      setStarting(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <DemoBanner on={limits?.demo_gpu} />
      <Step n={1} title="Your training file" km="ឯកសារបង្វឹករបស់អ្នក" done={file.kind === "ready"}
        hint={t("The examples your AI learns from: questions and the answers you want.")}>
        <FileDrop state={file} onFile={onFile} />
      </Step>

      <Step n={2} title="Choose a brain" km="ជ្រើសរើសខួរក្បាល" done={modelId === AUTO || !!model} delay={0.06}
        hint={t("Bigger brains give better answers but cost more.")}>
        {modelsError ? <p role="alert" className="text-[13px] font-medium text-red-600">{modelsError}</p>
          : !models ? <div className="flex justify-center py-6 text-brand-600"><Spinner /></div>
          : (
            <div role="radiogroup" aria-label={t("Choose a brain")} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[{ id: AUTO, label: "Auto", hint: "Autopilot picks the brain that fits your data and budget." }, ...models].map((m, i) => {
                const est = estimates[m.id];
                return (
                  <ChoiceCard key={m.id} selected={m.id === modelId} onSelect={() => setModelId(m.id)}
                    icon={m.id === AUTO ? <IconSparkles /> : MODEL_ICONS[Math.min(i - 1, MODEL_ICONS.length - 1)]}
                    title={t(m.label)} hint={t(m.hint)}
                    badge={m.id === AUTO ? <Badge tone="done">{t("Recommended")}</Badge> : undefined}
                    aside={datasetId && (
                      estimating ? <span className="text-xs text-neutral-400">{t("Working out the price…")}</span>
                        : est?.estimate ? <Badge tone="brand">{t("about {usd}", { usd: usd(est.estimate.usd) })}</Badge>
                        : est?.error ? <span className="text-xs text-neutral-500">{t("Not available right now")}</span>
                        : null
                    )} />
                );
              })}
            </div>
          )}
      </Step>

      <Step n={3} title="How hard should it learn?" km="តើគួររៀនខ្លាំងប៉ុណ្ណា?" done delay={0.12}
        hint={t("More effort usually means better answers, a longer wait and a higher price.")}>
        <div role="radiogroup" aria-label={t("How hard should it learn?")} className="grid gap-3 sm:grid-cols-3">
          {EFFORTS.map((x) => (
            <ChoiceCard key={x.id} selected={x.id === effort} onSelect={() => setEffort(x.id)} icon={x.icon}
              title={t(x.title)} hint={t(x.hint)}
              badge={x.id === "standard" ? <Badge tone="done">{t("Recommended")}</Badge> : undefined} />
          ))}
        </div>
      </Step>

      <Step n={4} title="Where to save your trained AI" km="កន្លែងរក្សាទុក AI ដែលបានបង្វឹក" done={!!hfRepo && !saveProblem} delay={0.18}
        hint={t("The rented computer is wiped when the training ends, so your AI is saved to Hugging Face.")}>
        {hfConnected === false ? (
          <div role="status" className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-neutral-200 bg-neutral-50 px-4 py-3 text-sm text-neutral-700">
            <IconCloudOff size={18} className="shrink-0 text-neutral-500" />
            <span className="flex min-w-0 flex-1 flex-col">
              <span>{t("Saving is not set up yet. Ask your admin to connect Hugging Face in Settings.")}</span>
              <KmSub className="text-[11px] text-neutral-500">ការរក្សាទុកមិនទាន់បានរៀបចំនៅឡើយទេ</KmSub>
            </span>
            {role === "admin" && (
              <Link href="/admin/settings" className="inline-flex items-center gap-1 rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-neutral-800 shadow-sm ring-1 ring-neutral-200 hover:bg-neutral-100">
                {t("Open settings")}<IconArrowRight size={14} />
              </Link>
            )}
          </div>
        ) : (
          <Field label="Hugging Face repo" km="ឃ្លាំង Hugging Face" error={hfError ?? undefined}
            hint={t("Written as owner/name. It is kept private.")}>
            <Input value={hfTyped ?? suggestion} onChange={(e) => setHfTyped(e.target.value)}
              placeholder={`my-team/${repoName(name) || "support-bot"}`} spellCheck={false} />
          </Field>
        )}
      </Step>

      <Step n={5} title="Your spending limit" km="ដែនកំណត់ចំណាយរបស់អ្នក" done={spendValue != null} delay={0.24}
        hint={t("You are never charged more than your limit.")}>
        <Field label="Most this training may spend" km="ចំណាយច្រើនបំផុត" className="sm:max-w-xs"
          error={!spend.ok || (spend.ok && spendValue == null) ? t("Enter an amount in dollars, for example 5.") : undefined}
          hint={teamLimit != null ? t("It stops by itself before going over this. Your team allows up to {usd}.", { usd: usd(teamLimit) })
            : t("It stops by itself before going over this.")}>
          <div className="relative">
            <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-sm font-semibold text-neutral-500">$</span>
            <Input inputMode="decimal" value={maxSpend} onChange={(e) => setMaxSpend(e.target.value)} className="pl-7 tabular-nums" />
          </div>
        </Field>
        <div className="border-t border-neutral-100 pt-3">
          <button
            type="button"
            aria-expanded={showAdvanced}
            onClick={() => setShowAdvanced((v) => !v)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-neutral-600 hover:text-neutral-900"
          >
            {t("Advanced settings")}
            <IconChevronDown size={14} className={showAdvanced ? "rotate-180 transition-transform" : "transition-transform"} />
          </button>
          {showAdvanced && (
            <div className="mt-3 flex items-start justify-between gap-4 rounded-xl border border-neutral-200 bg-neutral-50/60 px-3.5 py-3">
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="text-[13px] font-semibold text-neutral-800">{t("Allow cheaper interruptible computers")}</span>
                <span className="text-xs text-neutral-500">
                  {t("Costs less. If the computer is taken back, training resumes automatically from a saved checkpoint.")}
                </span>
              </div>
              <Switch
                checked={allowInterruptible}
                onChange={setAllowInterruptible}
                label={t("Allow cheaper interruptible computers")}
              />
            </div>
          )}
        </div>
      </Step>

      <CostBar
        fileReady={file.kind === "ready"}
        estimate={current?.estimate ?? null}
        estimating={estimating}
        error={current?.error ?? null}
        maxSpend={spendValue}
        problem={saveProblem}
        pending={saveWait}
        onStart={() => { setStartError(null); setConfirm(true); }}
      />

      <Modal open={confirm} onClose={() => !starting && setConfirm(false)} title={t("Start this training?")}>
        {current?.estimate && brainLabel && (
          <div className="flex flex-col gap-4">
            <Field label="Give it a name" km="ដាក់ឈ្មោះ">
              <Input value={name} onChange={(e) => setName(e.target.value)} autoFocus />
            </Field>
            <dl className="flex flex-col divide-y divide-neutral-100 rounded-xl border border-neutral-200 text-sm">
              <Row k={t("Brain")} v={brainLabel} />
              <Row k={t("Effort")} v={t(effortTitle)} />
              <Row k={t("Estimated cost")} v={`${usd(current.estimate.usd)} · ${formatDuration(current.estimate.hours, t, num)}`} strong />
              <Row k={t("Your limit")} v={usd(spendValue ?? 0)} />
              <Row k={t("Saved to")} v={hfRepo} />
            </dl>
            <p className="text-[13px] leading-relaxed text-neutral-500">
              {t("It stops by itself if it ever reaches {cap}. The GPU is always switched off at the end, so nothing keeps charging.", { cap: usd(spendValue ?? 0) })}
            </p>
            {startError && <p role="alert" className="text-[13px] font-medium text-red-600">{startError}</p>}
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setConfirm(false)} disabled={starting}>{t("Cancel")}</Button>
              <Button variant="primary" loading={starting} onClick={start}>
                <IconRocket />{t("Yes, start ({usd})", { usd: usd(current.estimate.usd) })}
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

function Row({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4 px-3.5 py-2.5">
      <dt className="text-neutral-500">{k}</dt>
      <dd className={strong ? "font-bold text-neutral-900 tabular-nums" : "font-semibold text-neutral-800"}>{v}</dd>
    </div>
  );
}
