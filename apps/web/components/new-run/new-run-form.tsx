"use client";

// Start a new training: four numbered steps (file, brain, effort, budget) above a sticky bar that always shows the
// price in dollars. Start opens a confirm dialog; confirming sends POST /api/runs and opens the run page.

import { IconBolt, IconBrain, IconCpu, IconFeather, IconRocket, IconScale, IconTarget } from "@tabler/icons-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Badge, Button, Field, Input, Modal, Spinner } from "@/components/kit";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { parseDollars } from "@/lib/money";
import type { Effort, Estimate, ModelCard, NewRun, RunDetail } from "@/lib/runs-types";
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

const EFFORTS: { id: Effort; title: string; hint: string; icon: React.ReactNode }[] = [
  { id: "quick", title: "Quick", hint: "A short first try. The cheapest and fastest.", icon: <IconBolt /> },
  { id: "standard", title: "Standard", hint: "Right for most files. A good balance of cost and quality.", icon: <IconScale /> },
  { id: "thorough", title: "Thorough", hint: "Learns most carefully. Costs more and takes longer.", icon: <IconTarget /> },
];
const MODEL_ICONS = [<IconFeather key="s" />, <IconBrain key="m" />, <IconCpu key="l" />];

type ModelEstimate = { estimate?: Estimate; error?: string };

export function NewRunForm() {
  const { t, num } = useI18n();
  const router = useRouter();
  const usd = (n: number) => formatUsd(n, num);

  const [models, setModels] = useState<ModelCard[] | null>(null);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [file, setFile] = useState<FileState>({ kind: "empty" });
  const [modelId, setModelId] = useState<string | null>(null);
  const [effort, setEffort] = useState<Effort>("standard");
  const [teamLimit, setTeamLimit] = useState<number | null>(null);
  const [maxSpend, setMaxSpend] = useState(String(FALLBACK_RUN_LIMIT));
  const [hfRepo, setHfRepo] = useState("");
  const [estimates, setEstimates] = useState<Record<string, ModelEstimate>>({});
  const [estimating, setEstimating] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [name, setName] = useState("");
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const round = useRef(0);

  useEffect(() => {
    api<ModelCard[]>("/api/models")
      .then((ms) => { setModels(ms); setModelId((cur) => cur ?? ms[0]?.id ?? null); })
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

  // Price every brain for this file and effort (debounced), so each card can show its own cost.
  useEffect(() => {
    if (!datasetId || !models?.length) { setEstimates({}); setEstimating(false); return; }
    const mine = ++round.current;
    setEstimating(true);
    const timer = setTimeout(async () => {
      const results = await Promise.all(models.map(async (m): Promise<[string, ModelEstimate]> => {
        try {
          const estimate = await api<Estimate>("/api/runs/estimate", {
            method: "POST", body: JSON.stringify({ dataset_id: datasetId, model_id: m.id, effort }),
          });
          return [m.id, { estimate }];
        } catch (e) {
          return [m.id, { error: e instanceof ApiError ? e.message : t("Something went wrong. Please try again.") }];
        }
      }));
      if (mine !== round.current) return;
      setEstimates(Object.fromEntries(results));
      setEstimating(false);
    }, ESTIMATE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [datasetId, models, effort, t]);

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

  const spend = parseDollars(maxSpend);
  const spendValue = spend.ok && spend.value != null && spend.value > 0 ? spend.value : null;
  const hfError = hfRepo.trim() && !HF_REPO.test(hfRepo.trim()) ? t("Write it as owner/name, for example my-team/support-bot.") : null;
  const current = modelId ? estimates[modelId] : undefined;
  const model = models?.find((m) => m.id === modelId);
  const effortTitle = EFFORTS.find((x) => x.id === effort)?.title ?? "";

  const start = async () => {
    if (!datasetId || !modelId || spendValue == null) return;
    setStarting(true);
    setStartError(null);
    const body: NewRun = {
      name: name.trim() || t("My training"), dataset_id: datasetId, model_id: modelId, effort,
      max_spend_usd: spendValue, hf_repo: hfRepo.trim() || null,
    };
    try {
      const run = await api<RunDetail>("/api/runs", { method: "POST", body: JSON.stringify(body) });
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

      <Step n={2} title="Choose a brain" km="ជ្រើសរើសខួរក្បាល" done={!!model} delay={0.06}
        hint={t("Bigger brains give better answers but cost more.")}>
        {modelsError ? <p role="alert" className="text-[13px] font-medium text-red-600">{modelsError}</p>
          : !models ? <div className="flex justify-center py-6 text-brand-600"><Spinner /></div>
          : (
            <div role="radiogroup" aria-label={t("Choose a brain")} className="grid gap-3 sm:grid-cols-3">
              {models.map((m, i) => {
                const est = estimates[m.id];
                return (
                  <ChoiceCard key={m.id} selected={m.id === modelId} onSelect={() => setModelId(m.id)}
                    icon={MODEL_ICONS[Math.min(i, MODEL_ICONS.length - 1)]} title={m.label} hint={m.hint}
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

      <Step n={4} title="Budget & saving" km="ថវិកា និងការរក្សាទុក" done={spendValue != null && !hfError} delay={0.18}
        hint={t("You are never charged more than your limit.")}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Most this training may spend" km="ចំណាយច្រើនបំផុត"
            error={!spend.ok || (spend.ok && spendValue == null) ? t("Enter an amount in dollars, for example 5.") : undefined}
            hint={teamLimit != null ? t("It stops by itself before going over this. Your team allows up to {usd}.", { usd: usd(teamLimit) })
              : t("It stops by itself before going over this.")}>
            <div className="relative">
              <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-sm font-semibold text-neutral-500">$</span>
              <Input inputMode="decimal" value={maxSpend} onChange={(e) => setMaxSpend(e.target.value)} className="pl-7 tabular-nums" />
            </div>
          </Field>
          <Field label="Save to Hugging Face (optional)" km="រក្សាទុកទៅ Hugging Face" error={hfError ?? undefined}
            hint={t("Leave empty to keep it here only.")}>
            <Input value={hfRepo} onChange={(e) => setHfRepo(e.target.value)} placeholder="my-team/support-bot" spellCheck={false} />
          </Field>
        </div>
      </Step>

      <CostBar
        fileReady={file.kind === "ready"}
        estimate={current?.estimate ?? null}
        estimating={estimating}
        error={current?.error ?? null}
        maxSpend={spendValue}
        problem={hfError}
        onStart={() => { setStartError(null); setConfirm(true); }}
      />

      <Modal open={confirm} onClose={() => !starting && setConfirm(false)} title={t("Start this training?")}>
        {current?.estimate && model && (
          <div className="flex flex-col gap-4">
            <Field label="Give it a name" km="ដាក់ឈ្មោះ">
              <Input value={name} onChange={(e) => setName(e.target.value)} autoFocus />
            </Field>
            <dl className="flex flex-col divide-y divide-neutral-100 rounded-xl border border-neutral-200 text-sm">
              <Row k={t("Brain")} v={model.label} />
              <Row k={t("Effort")} v={t(effortTitle)} />
              <Row k={t("Estimated cost")} v={`${usd(current.estimate.usd)} · ${formatDuration(current.estimate.hours, t, num)}`} strong />
              <Row k={t("Your limit")} v={usd(spendValue ?? 0)} />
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
