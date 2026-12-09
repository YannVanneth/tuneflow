"use client";

// One settings group as a form, shared by the setup wizard ("wizard": Save & continue, Skip) and Admin → Settings
// ("edit": Save). Secret fields start blank: the API never sends them back, only whether one is stored, and a blank
// secret on save keeps the stored one.

import { IconArrowRight, IconChevronRight, IconDeviceFloppy } from "@tabler/icons-react";
import { useState } from "react";
import { Button, Field, Input, Select, useToast } from "@/components/kit";
import { TestButton } from "@/components/test-button";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { SETTINGS_SAVED_EVENT, type GroupName, type GroupValues, type SecretState, type SettingsResponse, type TestResult } from "@/lib/types";

export type FieldDef = {
  name: string;
  label: string;
  km: string;
  hint?: string;
  kind?: "text" | "secret" | "select" | "number";
  options?: { value: string; label: string; km?: string }[];
  placeholder?: string;
  required?: boolean;
  /** Only under "Advanced settings" (technical words are allowed there). */
  advanced?: boolean;
  /** Shown only when this returns true for the current values. */
  show?: (values: GroupValues) => boolean;
};

export type StepMode = "wizard" | "edit";

export type StepProps = {
  mode: StepMode;
  /** The group's values as GET /api/settings returns them. */
  initial: GroupValues;
  onSaved?: (s: SettingsResponse) => void;
  onSkip?: () => void;
};

const isSecret = (v: unknown): v is SecretState => typeof v === "object" && v !== null && "is_set" in v;
const secretIsSet = (v: unknown) => isSecret(v) && v.is_set;

function startValues(fields: FieldDef[], initial: GroupValues): GroupValues {
  const out: GroupValues = {};
  for (const f of fields) {
    const v = initial[f.name];
    out[f.name] = f.kind === "secret" || isSecret(v) ? "" : v ?? "";
  }
  return out;
}

/** What to send: numbers as numbers, blank secrets left out (blank means "keep the stored one"). */
function payload(fields: FieldDef[], values: GroupValues): GroupValues {
  const out: GroupValues = {};
  for (const f of fields) {
    const v = values[f.name];
    if (f.kind === "secret") {
      if (typeof v === "string" && v.trim()) out[f.name] = v.trim();
    } else if (f.kind === "number") {
      out[f.name] = v === "" || v == null ? null : Number(v);
    } else {
      out[f.name] = typeof v === "string" ? v.trim() : v;
    }
  }
  return out;
}

export function SettingsForm({ group, fields, testable, mode, initial, onSaved, onSkip, children }: StepProps & {
  group: GroupName;
  fields: FieldDef[];
  testable?: boolean;
  /** Extra help shown between the fields and the buttons (e.g. a step-by-step guide). */
  children?: React.ReactNode;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const [values, setValues] = useState<GroupValues>(() => startValues(fields, initial));
  const [stored, setStored] = useState<GroupValues>(initial);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState<Set<string>>(new Set());

  const visible = (f: FieldDef) => !f.show || f.show(values);
  const set = (name: string, v: unknown) => {
    setValues((cur) => ({ ...cur, [name]: v }));
    setMissing((m) => { const n = new Set(m); n.delete(name); return n; });
  };

  const save = async () => {
    const gaps = fields.filter((f) => f.required && visible(f) && !String(values[f.name] ?? "").trim()
      && !(f.kind === "secret" && secretIsSet(stored[f.name])));
    if (gaps.length) {
      setMissing(new Set(gaps.map((f) => f.name)));
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const res = await api<SettingsResponse>(`/api/settings/${group}`, { method: "PUT", body: JSON.stringify(payload(fields, values)) });
      setStored(res.groups[group]);
      setValues((cur) => {
        const next = { ...cur };
        for (const f of fields) if (f.kind === "secret") next[f.name] = "";
        return next;
      });
      window.dispatchEvent(new Event(SETTINGS_SAVED_EVENT));
      if (mode === "edit") toast(t("Saved."), "ok");
      onSaved?.(res);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("Saving did not work. Please try again."));
    } finally {
      setSaving(false);
    }
  };

  const test = () => api<TestResult>(`/api/settings/${group}/test`, { method: "POST", body: JSON.stringify(payload(fields, values)) });

  const renderField = (f: FieldDef) => {
    const v = values[f.name];
    const secretSet = f.kind === "secret" && secretIsSet(stored[f.name]);
    const err = missing.has(f.name) ? t("Fill this in to continue.") : undefined;
    if (f.kind === "select") {
      return (
        <Field key={f.name} label={f.label} km={f.km} hint={f.hint} error={err}>
          <Select aria-label={f.label} value={String(v ?? "")} onChange={(e) => set(f.name, e.target.value)}>
            {f.options?.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </Select>
        </Field>
      );
    }
    return (
      <Field key={f.name} label={f.label} km={f.km} error={err}
        hint={secretSet ? t("Already saved. Leave this blank to keep it, or paste a new one.") : f.hint}>
        <Input
          type={f.kind === "secret" ? "password" : f.kind === "number" ? "number" : "text"}
          inputMode={f.kind === "number" ? "decimal" : undefined}
          min={f.kind === "number" ? 0 : undefined}
          autoComplete={f.kind === "secret" ? "new-password" : "off"}
          spellCheck={false}
          value={String(v ?? "")}
          placeholder={secretSet ? "••••••••" : f.placeholder}
          onChange={(e) => set(f.name, e.target.value)}
        />
      </Field>
    );
  };

  const basic = fields.filter((f) => !f.advanced && visible(f));
  const advanced = fields.filter((f) => f.advanced && visible(f));

  return (
    <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); void save(); }} noValidate>
      {basic.map(renderField)}
      {advanced.length > 0 && (
        <details className="group rounded-lg border border-neutral-200 px-3 py-2.5">
          <summary className="flex cursor-pointer list-none items-center gap-1.5 text-[13px] font-semibold text-neutral-700">
            <IconChevronRight size={15} className="transition-transform group-open:rotate-90" />
            {t("Advanced settings")}
            <span lang="km" className="font-khmer text-[11px] font-normal text-neutral-500">ការកំណត់កម្រិតខ្ពស់</span>
          </summary>
          <div className="mt-3 flex flex-col gap-4">{advanced.map(renderField)}</div>
        </details>
      )}
      {children}
      {error && <p role="alert" className="text-[13px] font-medium text-red-600">{error}</p>}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-4">
        {testable ? <TestButton onTest={test} /> : <span />}
        <div className="flex items-center gap-2">
          {mode === "wizard" && onSkip && (
            <Button variant="ghost" onClick={onSkip}>{t("Skip")}</Button>
          )}
          <Button type="submit" variant="primary" loading={saving}>
            {mode === "wizard" ? <>{t("Save & continue")}<IconArrowRight /></> : <><IconDeviceFloppy />{t("Save")}</>}
          </Button>
        </div>
      </div>
    </form>
  );
}
