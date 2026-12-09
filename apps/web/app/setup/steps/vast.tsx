"use client";

import { SettingsForm, type FieldDef, type StepProps } from "@/components/settings-form";

const FIELDS: FieldDef[] = [
  {
    name: "api_key", label: "Vast.ai API key", km: "សោ API របស់ Vast.ai", kind: "secret", required: true,
    hint: "Find it on vast.ai → Account → API Keys. You pay Vast.ai directly for the time you use.",
  },
];

export function VastStep(props: StepProps) {
  return <SettingsForm group="vast" fields={FIELDS} testable {...props} />;
}
