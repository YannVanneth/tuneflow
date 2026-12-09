"use client";

import { SettingsForm, type FieldDef, type StepProps } from "@/components/settings-form";

const FIELDS: FieldDef[] = [
  {
    name: "mode", label: "How people reach this app", km: "របៀបដែលមនុស្សចូលមកកម្មវិធីនេះ", kind: "select", required: true,
    options: [
      { value: "tunnel", label: "Built-in tunnel (easiest, no setup)" },
      { value: "custom", label: "My own web address" },
    ],
    hint: "The rented training computers send progress back to this address.",
  },
  {
    name: "custom_url", label: "Your web address", km: "អាសយដ្ឋានគេហទំព័ររបស់អ្នក", placeholder: "https://tuneflow.example.com",
    required: true, show: (v) => v.mode === "custom", hint: "Starts with https://",
  },
];

export function PublicUrlStep(props: StepProps) {
  return <SettingsForm group="public_url" fields={FIELDS} testable {...props} />;
}
