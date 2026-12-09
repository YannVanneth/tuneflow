"use client";

import { SettingsForm, type FieldDef, type StepProps } from "@/components/settings-form";

const FIELDS: FieldDef[] = [
  {
    name: "user_monthly_budget_usd", label: "Monthly budget per person (US$)", km: "ថវិកាប្រចាំខែសម្រាប់ម្នាក់ (ដុល្លារ)", kind: "number",
    required: true, hint: "New team members can spend up to this much each month. You can change it per person later.",
  },
  {
    name: "run_max_spend_usd", label: "Most one training may cost (US$)", km: "តម្លៃខ្ពស់បំផុតសម្រាប់ការបង្វឹកម្តង (ដុល្លារ)", kind: "number",
    required: true, hint: "A training stops before it spends more than this.",
  },
  { name: "runner_image", label: "Runner image", km: "រូបភាពកម្មវិធីបង្វឹក", advanced: true, required: true },
  { name: "gguf_quant", label: "GGUF quantization", km: "កម្រិតបង្រួម GGUF", advanced: true, required: true, hint: "q4_k_m suits most laptops." },
];

export function DefaultsStep(props: StepProps) {
  return <SettingsForm group="defaults" fields={FIELDS} {...props} />;
}
