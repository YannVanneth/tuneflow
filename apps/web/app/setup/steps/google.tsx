"use client";

import { IconCheck, IconCopy } from "@tabler/icons-react";
import { useEffect, useState } from "react";
import { IconButton } from "@/components/kit";
import { SettingsForm, type FieldDef, type StepProps } from "@/components/settings-form";
import { useI18n } from "@/lib/i18n";

const FIELDS: FieldDef[] = [
  { name: "client_id", label: "Client ID", km: "លេខសម្គាល់កម្មវិធី", required: true, placeholder: "…apps.googleusercontent.com" },
  { name: "client_secret", label: "Client secret", km: "លេខសម្ងាត់កម្មវិធី", kind: "secret", required: true },
];

const GUIDE = [
  "Open console.cloud.google.com and create a project (any name).",
  "Turn on the Google Drive API for that project.",
  "Under Credentials, create an OAuth client ID of type “Web application”.",
  "Paste the redirect address shown above into “Authorised redirect URIs” and save.",
  "Copy the Client ID and Client secret Google shows you into the boxes above.",
];

function RedirectUri() {
  const { t } = useI18n();
  const [uri, setUri] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => setUri(`${location.origin}/api/integrations/google/callback`), []);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(uri);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {}
  };
  return (
    <div className="flex flex-col gap-1.5">
      <span className="flex flex-col">
        <span className="text-[13px] font-semibold text-neutral-700">{t("Redirect address")}</span>
        <span lang="km" className="font-khmer text-[11px] text-neutral-500">អាសយដ្ឋានបញ្ជូនបន្ត</span>
      </span>
      <div className="flex items-center gap-1 rounded-lg border border-neutral-200 bg-neutral-50 py-1 pr-1 pl-3">
        <code className="min-w-0 flex-1 truncate font-mono text-xs">{uri}</code>
        <IconButton label={copied ? t("Copied") : t("Copy")} onClick={copy}>
          {copied ? <IconCheck className="text-emerald-600" /> : <IconCopy />}
        </IconButton>
      </div>
    </div>
  );
}

export function GoogleStep(props: StepProps) {
  const { t, num } = useI18n();
  return (
    <SettingsForm group="google" fields={FIELDS} testable {...props}>
      <RedirectUri />
      <ol className="flex flex-col gap-2 rounded-lg border border-neutral-200 bg-neutral-50/60 p-3">
        {GUIDE.map((s, i) => (
          <li key={s} className="flex gap-2.5 text-[13px] text-neutral-700">
            <span className="grid size-5 shrink-0 place-items-center rounded-full bg-brand-600 text-[11px] font-bold text-white">{num(i + 1)}</span>
            <span>{t(s)}</span>
          </li>
        ))}
      </ol>
    </SettingsForm>
  );
}
