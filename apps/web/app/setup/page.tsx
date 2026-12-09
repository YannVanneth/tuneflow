"use client";

// First-run setup wizard. Where it opens is decided from GET /api/setup/status, so a reload resumes at the first
// unfinished step and never creates the admin twice:
//   no users yet            → admin step
//   setup not finished      → first group still missing (skipped optional steps are remembered), else defaults
//   setup finished          → "/" (which sends a signed-out visitor to /login)

import { IconCheck } from "@tabler/icons-react";
import { AnimatePresence, motion } from "motion/react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Card, Spinner, KmSub } from "@/components/kit";
import { LangToggle } from "@/components/lang-toggle";
import { Logo } from "@/components/logo";
import type { StepProps } from "@/components/settings-form";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { GroupName, SettingsResponse, SetupStatus, User } from "@/lib/types";
import { AdminStep } from "./steps/admin";
import { DefaultsStep } from "./steps/defaults";
import { DoneStep } from "./steps/done";
import { GoogleStep } from "./steps/google";
import { HuggingFaceStep } from "./steps/huggingface";
import { RESUMABLE, STEPS, type StepId } from "./steps/index";
import { LlmStep } from "./steps/llm";
import { PublicUrlStep } from "./steps/public-url";
import { VastStep } from "./steps/vast";

const FORMS: Partial<Record<GroupName, (p: StepProps) => React.ReactNode>> = {
  public_url: PublicUrlStep,
  vast: VastStep,
  llm: LlmStep,
  google: GoogleStep,
  huggingface: HuggingFaceStep,
  defaults: DefaultsStep,
};

const SKIPPED_KEY = "tf.setup.skipped";

function readSkipped(): Set<string> {
  try {
    return new Set(JSON.parse(sessionStorage.getItem(SKIPPED_KEY) ?? "[]") as string[]);
  } catch {
    return new Set();
  }
}

function writeSkipped(s: Set<string>) {
  try { sessionStorage.setItem(SKIPPED_KEY, JSON.stringify([...s])); } catch {}
}

export default function SetupPage() {
  const router = useRouter();
  const { t, num } = useI18n();
  const [step, setStep] = useState<StepId | null>(null);
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSettings = useCallback(async () => setSettings(await api<SettingsResponse>("/api/settings")), []);

  useEffect(() => {
    (async () => {
      try {
        const status = await api<SetupStatus>("/api/setup/status");
        if (status.completed) return router.replace("/");
        if (status.needs_admin) return setStep("admin");
        let me: User;
        try {
          me = await api<User>("/api/auth/me");
        } catch (e) {
          if (e instanceof ApiError && e.status === 401) return router.replace("/login");
          throw e;
        }
        if (me.role !== "admin") return router.replace("/");
        await loadSettings();
        const skipped = readSkipped();
        setStep(RESUMABLE.find((g) => !status.status[g] && !skipped.has(g)) ?? "defaults");
      } catch (e) {
        setError(e instanceof ApiError ? e.message : t("Something went wrong. Please try again."));
      }
    })();
    // Runs once on load; t is stable enough for the error text.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const index = STEPS.findIndex((s) => s.id === step);
  const meta = index >= 0 ? STEPS[index] : null;
  const next = () => setStep(STEPS[index + 1].id);

  const skip = () => {
    const s = readSkipped();
    s.add(step as string);
    writeSkipped(s);
    next();
  };

  const onAdminCreated = async () => {
    try {
      await loadSettings();
      setStep("public_url");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("Something went wrong. Please try again."));
    }
  };

  const finish = () => {
    writeSkipped(new Set());
    router.replace("/");
  };

  const canJump = step !== null && step !== "admin" && step !== "done";

  return (
    <div className="flex min-h-full flex-col md:flex-row">
      <aside className="flex shrink-0 flex-col gap-6 border-b border-neutral-200 bg-neutral-100/80 px-4 py-5 md:w-[264px] md:border-r md:border-b-0">
        <Logo />
        <nav aria-label={t("Setup steps")} className="hidden flex-col gap-0.5 md:flex">
          <p className="px-2 pb-1 text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t("Setup")}</p>
          {STEPS.filter((s) => s.id !== "done").map((s, i) => {
            const current = s.id === step;
            const done = index > i;
            const jump = canJump && s.id !== "admin";
            return (
              <button key={s.id} type="button" disabled={!jump} onClick={() => setStep(s.id)}
                aria-current={current ? "step" : undefined}
                className={cn("flex items-center gap-2.5 rounded-xl px-2 py-2 text-left transition-colors",
                  jump && "hover:bg-neutral-200/60",
                  current && "bg-white shadow-sm ring-1 ring-neutral-200")}>
                <span className={cn("grid size-6 shrink-0 place-items-center rounded-full text-[11px] font-bold",
                  done ? "bg-emerald-500 text-white" : current ? "bg-brand-600 text-white" : "border border-neutral-300 bg-white text-neutral-500")}>
                  {done ? <IconCheck size={13} stroke={3} /> : num(i + 1)}
                </span>
                <span className="flex min-w-0 flex-col leading-tight">
                  <span className={cn("truncate text-sm", current ? "font-semibold text-neutral-900" : "text-neutral-700")}>{t(s.name)}</span>
                  <KmSub className="truncate text-[11px] text-neutral-500">{s.km}</KmSub>
                  {s.optional && <span className="truncate text-[11px] text-neutral-500">{t("optional")}</span>}
                </span>
              </button>
            );
          })}
        </nav>
        <LangToggle className="mt-auto self-start" />
      </aside>

      <main className="flex min-w-0 flex-1 justify-center px-4 py-6 sm:px-6 lg:py-10">
        <div className="flex w-full max-w-2xl flex-col gap-5">
          {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          {!meta && !error && <div className="grid place-items-center py-20 text-brand-600"><Spinner /></div>}
          <AnimatePresence mode="wait">
            {meta && (
              <motion.div key={meta.id} initial={{ opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.25 }} className="flex flex-col gap-5">
                {meta.id !== "done" && (
                  <header className="flex flex-col gap-1">
                    <p className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">
                      {t("Step {n} of {total}", { n: num(index + 1), total: num(STEPS.length - 1) })}
                      {meta.optional && ` · ${t("optional")}`}
                    </p>
                    <KmSub as="p" className="text-sm text-brand-600">{meta.km}</KmSub>
                    <h1 className="text-xl font-semibold tracking-tight">{t(meta.title)}</h1>
                    <p className="text-sm text-neutral-500">{t(meta.description)}</p>
                  </header>
                )}
                <Card glow={false}>
                  {meta.id === "admin" && <AdminStep onCreated={onAdminCreated} />}
                  {meta.id === "done" && <DoneStep onFinish={finish} />}
                  {meta.id in FORMS && settings && (() => {
                    const Form = FORMS[meta.id as GroupName]!;
                    return (
                      <Form key={meta.id} mode="wizard" initial={settings.groups[meta.id as GroupName]}
                        onSaved={(s) => { setSettings(s); next(); }}
                        onSkip={meta.optional ? skip : undefined} />
                    );
                  })()}
                </Card>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </main>
    </div>
  );
}
