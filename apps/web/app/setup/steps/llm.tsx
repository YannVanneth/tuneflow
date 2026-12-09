"use client";

import { SettingsForm, type FieldDef, type StepProps } from "@/components/settings-form";

const FIELDS: FieldDef[] = [
  {
    name: "provider", label: "AI provider", km: "អ្នកផ្តល់សេវា AI", kind: "select", required: true,
    options: [
      { value: "anthropic", label: "Anthropic (Claude)" },
      { value: "openai", label: "OpenAI" },
      { value: "openai_compatible", label: "Another service that works like OpenAI" },
    ],
    hint: "This AI writes practice examples from your documents.",
  },
  {
    name: "base_url", label: "Service address", km: "អាសយដ្ឋានសេវា", placeholder: "https://example.com/v1",
    required: true, show: (v) => v.provider === "openai_compatible",
  },
  { name: "api_key", label: "API key", km: "សោ API", kind: "secret", required: true, hint: "Copy it from your AI provider's website." },
  { name: "model", label: "Model name", km: "ឈ្មោះម៉ូដែល", required: true, hint: "Leave the suggested one if you are not sure." },
];

export function LlmStep(props: StepProps) {
  return <SettingsForm group="llm" fields={FIELDS} testable {...props} />;
}
