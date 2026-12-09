"use client";
// One setting of a step, drawn by its `kind`: cards for a choice, stops on a slider, a switch, a $ box, the brain
// cards and the training-file picker. A setting that allows Auto has an "Auto" choice that leaves it to Autopilot.

import { IconCheck, IconFileUpload, IconSparkles, IconWand } from "@tabler/icons-react";
import Link from "next/link";
import { createContext, useContext, useEffect, useId, useRef, useState } from "react";
import { Spinner, Switch, inputClass } from "@/components/kit";
import { uploadDataset } from "@/components/new-run/upload";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { parseDollars } from "@/lib/money";
import { useI18n } from "@/lib/i18n";
import type { DatasetOut, ModelCard } from "@/lib/runs-types";
import type { NodeField } from "@/lib/workflow-types";
import { autoValue, isAuto } from "./graph-ops";

/** The project the canvas belongs to, so making examples from documents comes back to it. */
export const ProjectIdCtx = createContext<string | null>(null);

export type FieldInputProps = {
  field: NodeField;
  value: unknown;
  onChange: (value: unknown) => void;
  disabled?: boolean;
  /** A plain sentence about what's wrong with this value, from the check. */
  error?: string | null;
};

export function FieldInput(props: FieldInputProps) {
  const { field } = props;
  switch (field.kind) {
    case "select": return <ChoiceField {...props} />;
    case "slider": return <SliderField {...props} />;
    case "toggle": return <ToggleField {...props} />;
    case "money": return <AmountField {...props} money />;
    case "number": return <AmountField {...props} />;
    case "text": return <TextField {...props} />;
    case "model": return <ModelField {...props} />;
    case "dataset": return <DatasetField {...props} />;
    default: return null;
  }
}

/** The label, the one-line help and the error around a control. */
function Shell({ field, labelFor, labelId, error, aside, children }: {
  field: NodeField; labelFor?: string; labelId?: string; error?: string | null; aside?: React.ReactNode; children: React.ReactNode;
}) {
  const { t } = useI18n();
  const Label = labelFor ? "label" : "span";
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-0.5">
          <Label id={labelId} htmlFor={labelFor} className="text-[13px] font-semibold text-neutral-700">{t(field.label)}</Label>
          {field.help && <span className="text-xs text-neutral-500">{t(field.help)}</span>}
        </div>
        {aside}
      </div>
      {children}
      {error && <span role="alert" className="text-xs font-medium text-red-600">{t(error)}</span>}
    </div>
  );
}

/** A choice drawn as a card with a radio inside, so it reads and works like a radio button. */
function ChoiceCard({ name, checked, disabled, onSelect, title, hint, auto, children }: {
  name: string; checked: boolean; disabled?: boolean; onSelect: () => void; title: string; hint?: string | null;
  auto?: boolean; children?: React.ReactNode;
}) {
  return (
    <label className={cn(
      "relative flex cursor-pointer items-start gap-2.5 rounded-xl border bg-white px-3 py-2.5 transition",
      checked ? "border-brand-500 bg-brand-50/60 ring-2 ring-brand-500/15" : "border-neutral-200 hover:border-brand-300 hover:bg-neutral-50",
      disabled && "cursor-default opacity-60 hover:border-neutral-200 hover:bg-white",
      "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-brand-500",
    )}>
      <input type="radio" name={name} className="sr-only" checked={checked} disabled={disabled} onChange={onSelect} />
      <span className={cn("mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border",
        checked ? "border-brand-600 bg-brand-600 text-white" : "border-neutral-300 bg-white")}>
        {checked && <IconCheck className="size-3" stroke={3} aria-hidden />}
      </span>
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="flex items-center gap-1.5 text-sm font-semibold text-neutral-900">
          {auto && <IconSparkles className="size-3.5 text-brand-600" aria-hidden />}
          {title}
        </span>
        {hint && <span className="text-xs text-neutral-500">{hint}</span>}
        {children}
      </span>
    </label>
  );
}

function ChoiceField({ field, value, onChange, disabled, error }: FieldInputProps) {
  const { t } = useI18n();
  const name = useId();
  const labelId = useId();
  const options = field.options ?? [];
  const auto = isAuto(field, value);
  return (
    <Shell field={field} labelId={labelId} error={error}>
      <div role="radiogroup" aria-labelledby={labelId} className={cn("grid gap-2", options.length > 2 && "sm:grid-cols-1")}>
        {field.auto_allowed && (
          <ChoiceCard name={name} checked={auto} disabled={disabled} onSelect={() => onChange(autoValue(field))} auto
            title={t("Auto")} hint={t("Autopilot picks what fits your data and budget.")} />
        )}
        {options.map((o) => (
          <ChoiceCard key={o.value} name={name} checked={!auto && value === o.value} disabled={disabled}
            onSelect={() => onChange(o.value)} title={t(o.label)} hint={o.hint ? t(o.hint) : null} />
        ))}
      </div>
    </Shell>
  );
}

function SliderField({ field, value, onChange, disabled, error }: FieldInputProps) {
  const { t } = useI18n();
  const id = useId();
  const options = field.options ?? [];
  const index = Math.max(0, options.findIndex((o) => o.value === value));
  const current = options[index];
  return (
    <Shell field={field} labelFor={id} error={error}>
      <div className="flex flex-col gap-1.5 px-1">
        <input id={id} type="range" min={0} max={Math.max(0, options.length - 1)} step={1} value={index} disabled={disabled}
          aria-valuetext={current ? t(current.label) : undefined}
          onChange={(e) => onChange(options[Number(e.target.value)]?.value ?? null)}
          className="w-full cursor-pointer accent-brand-600 disabled:cursor-default" />
        <div className="flex justify-between text-[11px] font-semibold text-neutral-500" aria-hidden>
          {options.map((o, i) => (
            <span key={o.value} className={cn(i === index && "text-brand-700")}>{t(o.label)}</span>
          ))}
        </div>
        {current?.hint && <p className="text-xs text-neutral-500">{t(current.hint)}</p>}
      </div>
    </Shell>
  );
}

function ToggleField({ field, value, onChange, disabled, error }: FieldInputProps) {
  const { t } = useI18n();
  return (
    <Shell field={field} error={error} aside={
      <span className={cn(disabled && "pointer-events-none opacity-60")}>
        <Switch checked={value === true} onChange={(v) => onChange(v)} label={t(field.label)} />
      </span>
    }>
      {null}
    </Shell>
  );
}

/** The "Auto" pill next to a typed-in setting: pressed while Autopilot decides it. */
function AutoPill({ field, pressed, disabled, onPress }: { field: NodeField; pressed: boolean; disabled?: boolean; onPress: () => void }) {
  const { t } = useI18n();
  return (
    <button type="button" aria-pressed={pressed} disabled={disabled} onClick={onPress}
      aria-label={t("Auto: {label}", { label: t(field.label) })}
      className={cn("inline-flex h-7 shrink-0 items-center gap-1 rounded-full border px-2.5 text-xs font-semibold transition disabled:opacity-60",
        pressed ? "border-brand-500 bg-brand-600 text-white shadow-sm shadow-brand-900/20" : "border-neutral-200 bg-white text-neutral-600 hover:bg-neutral-50")}>
      <IconSparkles className="size-3.5" aria-hidden />
      {t("Auto")}
    </button>
  );
}

const shown = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? String(v) : "");

/** A number typed by a person: dollars for money, a plain number otherwise. Only valid numbers are saved. */
function AmountField({ field, value, onChange, disabled, error, money }: FieldInputProps & { money?: boolean }) {
  const { t } = useI18n();
  const id = useId();
  const [text, setText] = useState(shown(value));
  const [bad, setBad] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const auto = isAuto(field, value);

  // A change from outside (Auto, "Fix it for me") replaces what's typed.
  useEffect(() => {
    setText((cur) => (Number(cur) === value && cur.trim() !== "" ? cur : shown(value)));
    setBad(null);
  }, [value]);

  const type = (s: string) => {
    setText(s);
    const trimmed = s.trim().replace(/^\$/, "");
    if (trimmed === "") { setBad(null); onChange(null); return; }
    const parsed = parseDollars(trimmed);
    if (!parsed.ok || parsed.value == null) { setBad(money ? "Type an amount in dollars, like 5 or 12.50." : "Type a number, like 3."); return; }
    const n = parsed.value;
    if (field.min != null && n < field.min) {
      setBad(money ? t("The smallest amount is ${min}.", { min: field.min.toFixed(2) }) : t("Use a number from {min} to {max}.", { min: field.min, max: field.max ?? "…" }));
      return;
    }
    if (field.max != null && n > field.max) { setBad(t("Use a number from {min} to {max}.", { min: field.min ?? 0, max: field.max })); return; }
    setBad(null);
    onChange(n);
  };

  return (
    <Shell field={field} labelFor={id} error={bad ?? error} aside={field.auto_allowed && (
      <AutoPill field={field} pressed={auto} disabled={disabled}
        onPress={() => { if (auto) { input.current?.focus(); } else { setText(""); setBad(null); onChange(autoValue(field)); } }} />
    )}>
      <div className="relative">
        {money && <span aria-hidden className="pointer-events-none absolute inset-y-0 left-3 grid place-items-center text-sm font-semibold text-neutral-500">$</span>}
        <input ref={input} id={id} inputMode="decimal" value={text} disabled={disabled} aria-invalid={!!(bad ?? error)}
          placeholder={field.auto_allowed ? t("Auto") : field.placeholder ?? ""}
          onChange={(e) => type(e.target.value)}
          className={cn(inputClass, money && "pl-7", field.unit && !money && "pr-16")} />
        {field.unit && !money && (
          <span aria-hidden className="pointer-events-none absolute inset-y-0 right-3 grid place-items-center text-xs text-neutral-500">{t(field.unit)}</span>
        )}
      </div>
    </Shell>
  );
}

function TextField({ field, value, onChange, disabled, error }: FieldInputProps) {
  const id = useId();
  const { t } = useI18n();
  return (
    <Shell field={field} labelFor={id} error={error}>
      <input id={id} value={typeof value === "string" ? value : ""} disabled={disabled} placeholder={field.placeholder ? t(field.placeholder) : undefined}
        onChange={(e) => onChange(e.target.value.trim() === "" ? null : e.target.value)} className={inputClass} />
    </Shell>
  );
}

function ModelField({ field, value, onChange, disabled, error }: FieldInputProps) {
  const { t } = useI18n();
  const name = useId();
  const labelId = useId();
  const [models, setModels] = useState<ModelCard[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    api<ModelCard[]>("/api/models").then((m) => alive && setModels(m)).catch(() => alive && setFailed(true));
    return () => { alive = false; };
  }, []);
  const auto = isAuto(field, value);
  return (
    <Shell field={field} labelId={labelId} error={error}>
      <div role="radiogroup" aria-labelledby={labelId} className="grid gap-2">
        <ChoiceCard name={name} checked={auto} disabled={disabled} onSelect={() => onChange(autoValue(field))} auto
          title={t("Auto")} hint={t("Autopilot picks the brain that fits your data and budget.")} />
        {models?.map((m) => (
          <ChoiceCard key={m.id} name={name} checked={!auto && value === m.id} disabled={disabled}
            onSelect={() => onChange(m.id)} title={t(m.label)} hint={t(m.hint)} />
        ))}
        {!models && !failed && (
          <span className="flex items-center gap-2 px-1 text-xs text-neutral-500"><Spinner className="size-3" />{t("Getting the brains…")}</span>
        )}
        {failed && <span className="px-1 text-xs text-neutral-500">{t("Couldn't get the list of brains. Auto still works.")}</span>}
      </div>
    </Shell>
  );
}

function DatasetField({ field, value, onChange, disabled, error }: FieldInputProps) {
  const { t, num, lang } = useI18n();
  const name = useId();
  const labelId = useId();
  const uploadId = useId();
  const [files, setFiles] = useState<DatasetOut[] | null>(null);
  const [uploading, setUploading] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const selected = typeof value === "string" ? value : null;
  const projectId = useContext(ProjectIdCtx);
  const makeHref = projectId ? `/data/new?project=${encodeURIComponent(projectId)}` : "/data/new";

  useEffect(() => {
    let alive = true;
    api<DatasetOut[]>("/api/datasets")
      // Newest first, so a file just made is at the top.
      .then((list) => alive && setFiles(Array.isArray(list)
        ? [...list].sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? "")) : []))
      .catch(() => alive && setFiles([]));
    return () => { alive = false; };
  }, []);

  // The chosen file may not be in the list (for example a list that couldn't load): fetch it by itself.
  useEffect(() => {
    if (!files || !selected || files.some((f) => f.id === selected)) return;
    let alive = true;
    api<DatasetOut>(`/api/datasets/${encodeURIComponent(selected)}`)
      .then((d) => alive && d?.id === selected && setFiles((cur) => (cur && !cur.some((f) => f.id === d.id) ? [d, ...cur] : cur)))
      .catch(() => {});
    return () => { alive = false; };
  }, [files, selected]);

  const upload = async (file: File) => {
    setUploadError(null);
    setUploading(0);
    try {
      const d = await uploadDataset(file, (p) => setUploading(p));
      setFiles((cur) => [d, ...(cur ?? []).filter((f) => f.id !== d.id)]);
      onChange(d.id);
    } catch (e) {
      setUploadError(e instanceof ApiError ? e.message : "That file couldn't be uploaded. Please try again.");
    } finally {
      setUploading(null);
    }
  };

  return (
    <Shell field={field} labelId={labelId} error={error}>
      <div role="radiogroup" aria-labelledby={labelId} className="grid gap-2">
        {files === null && (
          <span className="flex items-center gap-2 px-1 text-xs text-neutral-500"><Spinner className="size-3" />{t("Getting your training files…")}</span>
        )}
        {files?.length === 0 && <span className="px-1 text-xs text-neutral-500">{t("You don't have a training file yet.")}</span>}
        {files?.map((f) => (
          <ChoiceCard key={f.id} name={name} checked={selected === f.id} disabled={disabled} onSelect={() => onChange(f.id)}
            title={f.filename} hint={[
              t("{n} examples", { n: num(f.n_examples.toLocaleString("en-US")) }),
              f.created_at ? t("Made {date}", { date: new Date(f.created_at).toLocaleDateString(lang === "km" ? "km-KH" : "en-US", { day: "numeric", month: "short", year: "numeric" }) }) : null,
            ].filter(Boolean).join(" · ")} />
        ))}
      </div>
      {!disabled && (
        <div className="flex flex-col gap-2 pt-1">
          <Link href={makeHref}
            className="flex items-center gap-3 rounded-xl border border-brand-200 bg-brand-50/70 px-3 py-2.5 text-left transition hover:border-brand-400 hover:bg-brand-50">
            <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-brand-600 text-white shadow-sm shadow-brand-900/30"><IconWand className="size-5" aria-hidden /></span>
            <span className="flex min-w-0 flex-col">
              <span className="text-[13px] font-semibold text-brand-800">{t("Make examples from my documents (PDF, Word, Excel…)")}</span>
              <span className="text-xs text-neutral-600">{t("We read your files and write the training examples for you.")}</span>
            </span>
          </Link>
          <label htmlFor={uploadId} className="inline-flex h-8 cursor-pointer items-center gap-1.5 self-start rounded-lg px-2 text-xs font-semibold text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand-500">
            {uploading != null ? <Spinner className="size-3" /> : <IconFileUpload className="size-4" aria-hidden />}
            {uploading != null ? t("Uploading… {pct}%", { pct: num(Math.round(uploading * 100)) }) : t("Upload ready-made examples (.jsonl)")}
            <input id={uploadId} type="file" accept=".jsonl" className="sr-only" disabled={uploading != null}
              onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void upload(f); }} />
          </label>
        </div>
      )}
      {uploadError && <span role="alert" className="text-xs font-medium text-red-600">{t(uploadError)}</span>}
    </Shell>
  );
}
