"use client";

import { SettingsForm, type FieldDef, type StepProps } from "@/components/settings-form";

const FIELDS: FieldDef[] = [
  { name: "client_id", label: "Client ID", km: "លេខសម្គាល់កម្មវិធី", hint: "From huggingface.co → Settings → Connected Apps." },
  { name: "client_secret", label: "Client secret", km: "លេខសម្ងាត់កម្មវិធី", kind: "secret" },
  {
    name: "fallback_token", label: "Write token (instead of the app details)", km: "សោសរសេរ (ជំនួសព័ត៌មានកម្មវិធី)", kind: "secret",
    hint: "A shared token from huggingface.co → Settings → Access Tokens. Everyone's results are saved to this account.",
  },
];

export function HuggingFaceStep(props: StepProps) {
  return <SettingsForm group="huggingface" fields={FIELDS} testable {...props} />;
}
