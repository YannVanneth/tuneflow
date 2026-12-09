"use client";

// One set of examples in the making: 1. add your files, 2. see the price, 3. make examples and follow along.
// Nothing calls the AI before the person has seen the price and confirmed it in the dialog. Training needs at
// least 10 examples, so never fewer are asked for. With a long list of files, the next step also shows at the top.

import { IconArrowDown, IconArrowLeft, IconArrowRight, IconSparkles } from "@tabler/icons-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Button, Modal, PAGE, PageHeader, Spinner } from "@/components/kit";
import { Step } from "@/components/new-run/parts";
import { LinkButton } from "@/components/runs/bits";
import { money } from "@/components/runs/format";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { BuildOut, GenEstimate, SourceOut } from "@/lib/builds-types";
import { count, fileProblem, minutesInWords, sourceBusy } from "./format";
import { goalLabel } from "./goal-cards";
import { PricePanel } from "./price-panel";
import { ProgressPanel, withProject } from "./progress-panel";
import { AddUrl, SourceDrop } from "./source-drop";
import { COLLAPSE_AFTER, SourceList, type Upload } from "./source-list";
import { eachLimited, uploadSource } from "./upload";
import { useBuild } from "./use-build";

const ESTIMATE_DEBOUNCE_MS = 400;
/** Training needs at least this many examples (the API refuses fewer). */
export const MIN_TRAIN_EXAMPLES = 10;

/** How many examples to ask for: the slider's number, else the suggestion, never fewer than 10. */
export function examplesToMake(target: number | null, suggested: number | null | undefined): number {
  return Math.max(MIN_TRAIN_EXAMPLES, target ?? suggested ?? MIN_TRAIN_EXAMPLES);
}

export function BuildView({ id, project }: { id: string; project?: string | null }) {
  const { t, num } = useI18n();
  const { build, error, set, reload } = useBuild(id);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [removing, setRemoving] = useState<string | null>(null);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const [target, setTarget] = useState<number | null>(null);
  const [estimate, setEstimate] = useState<GenEstimate | null>(null);
  const [estimating, setEstimating] = useState(false);
  const [estimateError, setEstimateError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const nextKey = useRef(0);

  const status = build?.status;
  const making = status === "generating" || status === "reviewing" || (status === "failed" && !retrying);
  const locked = status === "generating" || status === "reviewing";
  const sources = build?.sources ?? [];
  const readyIds = sources.filter((s) => s.status === "ready").map((s) => s.id).join(",");
  const waiting = !build ? null
    : sources.length === 0 && uploads.length === 0 ? t("Add at least one file or web page to see the price.")
    : uploads.some((u) => !u.error) || status === "extracting" || sources.some(sourceBusy) ? t("Your files are still being read. The price shows when they're done.")
    : !readyIds ? t("None of your files could be read. Add another file to see the price.")
    : null;
  const canEstimate = !!build && !making && !waiting;

  // The price follows the files and the slider (debounced, so dragging doesn't ask the server at every step).
  useEffect(() => {
    if (!canEstimate) { setEstimate(null); return; }
    let alive = true;
    setEstimating(true);
    const timer = setTimeout(async () => {
      try {
        const q = target == null ? "" : `?target=${target}`;
        const e = await api<GenEstimate>(`/api/builds/${encodeURIComponent(id)}/estimate${q}`);
        if (!alive) return;
        setEstimate(e);
        setEstimateError(null);
      } catch (e) {
        if (!alive) return;
        setEstimate(null);
        setEstimateError(e instanceof ApiError ? e.message : "The price could not be worked out. Please try again.");
      } finally {
        if (alive) setEstimating(false);
      }
    }, ESTIMATE_DEBOUNCE_MS);
    return () => { alive = false; clearTimeout(timer); };
  }, [canEstimate, id, target, readyIds]);

  const addFiles = (files: File[]) => {
    const bad: Upload[] = [];
    const good: { key: string; file: File }[] = [];
    for (const f of files) {
      const key = `u${nextKey.current++}`;
      const problem = fileProblem(f);
      if (problem) bad.push({ key, name: f.name, progress: 0, error: t(problem) });
      else good.push({ key, file: f });
    }
    setUploads((us) => [...us, ...bad, ...good.map(({ key, file }) => ({ key, name: file.name, progress: 0, error: null }))]);
    const patch = (key: string, p: Partial<Upload>) => setUploads((us) => us.map((u) => (u.key === key ? { ...u, ...p } : u)));
    void eachLimited(good, 3, async ({ key, file }) => {
      try {
        await uploadSource(id, file, (progress) => patch(key, { progress }));
        setUploads((us) => us.filter((u) => u.key !== key));
        await reload();
      } catch (e) {
        patch(key, { error: e instanceof ApiError ? t(e.message) : t("That file could not be added. Please try again.") });
      }
    });
  };

  const addUrl = async (url: string): Promise<string | null> => {
    try {
      await api<SourceOut>(`/api/builds/${encodeURIComponent(id)}/sources/url`, { method: "POST", body: JSON.stringify({ url }) });
      await reload();
      return null;
    } catch (e) {
      return e instanceof ApiError ? t(e.message) : t("That web page could not be added. Please try again.");
    }
  };

  const remove = async (sid: string) => {
    setRemoving(sid);
    setRemoveError(null);
    try {
      await api(`/api/builds/${encodeURIComponent(id)}/sources/${encodeURIComponent(sid)}`, { method: "DELETE" });
      await reload();
    } catch (e) {
      setRemoveError(e instanceof ApiError ? e.message : "That file could not be removed. Please try again.");
    } finally {
      setRemoving(null);
    }
  };

  const make = async () => {
    setStarting(true);
    setStartError(null);
    try {
      const b = await api<BuildOut>(`/api/builds/${encodeURIComponent(id)}/generate`, {
        method: "POST", body: JSON.stringify({ target_examples: examplesToMake(target, estimate?.n_examples) }),
      });
      set(b);
      setConfirm(false);
      setRetrying(false);
    } catch (e) {
      setStartError(e instanceof ApiError ? e.message : "Making examples could not start. Please try again.");
    } finally {
      setStarting(false);
    }
  };

  const back = (
    <Link href={project ? `/projects/${encodeURIComponent(project)}` : "/data"} className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900">
      <IconArrowLeft size={15} />{project ? t("Back to the project") : t("All your data")}
    </Link>
  );

  if (!build) {
    return (
      <div className={PAGE.form}>
        <PageHeader title={t("Your data")} actions={back} />
        {error ? <p role="alert" className="text-sm text-red-600">{t(error)}</p>
          : <div className="grid place-items-center py-16 text-brand-600"><Spinner /></div>}
      </div>
    );
  }

  const usd = (n: number) => money(n, num);
  const filesDone = readyIds.length > 0 && !waiting;
  const longList = sources.length + uploads.length > COLLAPSE_AFTER;
  // The main action again at the top, so a long list of files doesn't hide it.
  const topAction = status === "reviewing"
    ? <LinkButton href={withProject(`/data/${build.id}/review`, project)}>{t("Check your examples")}<IconArrowRight /></LinkButton>
    : longList && !making && filesDone
      ? <a href="#see-the-price" className="inline-flex h-9 items-center gap-2 rounded-lg bg-brand-600 px-3.5 text-sm font-semibold text-white shadow-sm shadow-brand-900/30 hover:bg-brand-700 [&_svg]:size-4">
          {t("See the price")}<IconArrowDown />
        </a>
      : null;

  return (
    <div className={PAGE.form}>
      <PageHeader title={build.name} description={t(goalLabel(build.goal))} actions={<>{back}{topAction}</>} />
      {error && <p role="status" className="-mt-2 text-xs text-amber-700">{t("Reconnecting…")}</p>}

      <Step n={1} title="Add your files" km="បន្ថែមឯកសាររបស់អ្នក" done={filesDone || locked}
        hint={locked ? t("These are the files your examples are made from.") : t("The documents your AI should learn from: handbooks, FAQs, policies, notes, spreadsheets.")}>
        {!locked && <SourceDrop onFiles={addFiles} compact={sources.length + uploads.length > 0} />}
        <SourceList sources={sources} uploads={uploads} onRemove={remove} removing={removing} locked={locked}
          onDismissUpload={(key) => setUploads((us) => us.filter((u) => u.key !== key))} />
        {removeError && <p role="alert" className="text-xs font-medium text-red-600">{t(removeError)}</p>}
        {!locked && <AddUrl onAdd={addUrl} />}
      </Step>

      {!making && (
        <div id="see-the-price" className="scroll-mt-6">
        <Step n={2} title="See the price" km="មើលតម្លៃ" done={false} delay={0.06}
          hint={t("An AI reads your files and writes practice examples. You see the price before anything is spent.")}>
          <PricePanel estimate={estimate} estimating={estimating} error={canEstimate ? estimateError : null} target={target}
            onTarget={setTarget} onMake={() => { setStartError(null); setConfirm(true); }} waiting={waiting} />
        </Step>
        </div>
      )}

      {making && (
        <Step n={2} title="Make your examples" km="បង្កើតឧទាហរណ៍របស់អ្នក" done={status === "reviewing"} delay={0.06}
          hint={t("An AI reads your files and writes practice examples for your AI to learn from.")}>
          <ProgressPanel build={build} project={project} onRetry={() => { setTarget(null); setRetrying(true); }} />
        </Step>
      )}

      <Modal open={confirm && !!estimate} onClose={() => !starting && setConfirm(false)}
        title={estimate ? t("Make about {n} examples?", { n: count(examplesToMake(target, estimate.n_examples), num) }) : ""}>
        {estimate && (
          <div className="flex flex-col gap-4">
            <p className="text-sm leading-relaxed text-neutral-600">
              {t("This costs about {usd} (at most {high}) and takes {time}. It comes out of your monthly budget, and stops before going over it.",
                { usd: usd(estimate.usd), high: usd(estimate.usd_high), time: minutesInWords(estimate.minutes, t, num) })}
            </p>
            {startError && <p role="alert" className="text-[13px] font-medium text-red-600">{t(startError)}</p>}
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setConfirm(false)} disabled={starting}>{t("Cancel")}</Button>
              <Button variant="primary" loading={starting} onClick={make}>
                <IconSparkles />{t("Make examples ({usd})", { usd: usd(estimate.usd) })}
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
