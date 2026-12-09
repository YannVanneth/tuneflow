"use client";

// "Run it on my computer" card for finished runs that saved a local-runnable model file.
// Shows where the file is saved (Hugging Face or Google Drive) plus copy-paste steps for Ollama and LM Studio.
// Plain words only on the default surface: never say "GGUF".

import { IconCheck, IconCopy, IconDeviceDesktop, IconDownload, IconExternalLink } from "@tabler/icons-react";
import { useState } from "react";
import { Card, IconButton } from "@/components/kit";
import { useI18n } from "@/lib/i18n";
import type { ArtifactOut, RunDetail } from "@/lib/runs-types";

const isLink = (uri: string) => /^https?:\/\//i.test(uri);

type DownloadLocation = {
  uri: string;
  source: "hf" | "drive" | "other";
  label: string;
  sizeBytes: number | null;
};

function downloadLocations(run: RunDetail): DownloadLocation[] {
  const seen = new Set<string>();
  const out: DownloadLocation[] = [];
  for (const a of run.artifacts) {
    if (a.kind !== "gguf" || !isLink(a.uri) || seen.has(a.uri)) continue;
    seen.add(a.uri);
    const outputTag = String(a.meta?.output ?? "");
    if (/huggingface\.co\//i.test(a.uri) || outputTag.startsWith("hf_hub")) {
      const repo = run.hf_repo || a.uri.replace(/^https?:\/\/huggingface\.co\//i, "");
      out.push({ uri: a.uri, source: "hf", label: repo, sizeBytes: a.size_bytes });
    } else if (/drive\.google\.com\//i.test(a.uri) || outputTag.startsWith("gdrive")) {
      out.push({ uri: a.uri, source: "drive", label: "Open in Google Drive", sizeBytes: a.size_bytes });
    } else {
      out.push({ uri: a.uri, source: "other", label: "Download file", sizeBytes: a.size_bytes });
    }
  }
  return out;
}

function recordedModelfile(artifacts: ArtifactOut[]): string | null {
  for (const a of artifacts) {
    if (a.kind !== "modelfile") continue;
    const text = typeof a.meta?.content === "string"
      ? a.meta.content
      : typeof a.meta?.text === "string"
        ? a.meta.text
        : null;
    if (text && text.trim()) return text.trim();
  }
  return null;
}

function modelSlug(name: string): string {
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return slug || "my-ai";
}

function CopyBlock({ text, copyLabel }: { text: string; copyLabel: string }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {}
  };

  return (
    <div className="relative rounded-xl border border-neutral-200 bg-neutral-50 p-3 pr-11">
      <pre className="overflow-x-auto font-mono text-xs leading-relaxed text-neutral-800">{text}</pre>
      <div className="absolute top-2 right-2">
        <IconButton label={copied ? t("Copied") : copyLabel} onClick={() => void copy()}>
          {copied ? <IconCheck className="text-emerald-600" /> : <IconCopy />}
        </IconButton>
      </div>
    </div>
  );
}

const LM_STUDIO_STEPS = [
  "Download the file from the link above.",
  "Open LM Studio and go to My Models.",
  "Import the downloaded file, then start chatting.",
];

export function RunLocallyCard({ run }: { run: RunDetail }) {
  const { t, num } = useI18n();
  const locations = downloadLocations(run);
  if (locations.length === 0) return null;

  const modelfile = recordedModelfile(run.artifacts);
  const slug = modelSlug(run.name);
  const ollamaCommands = `ollama create ${slug} -f Modelfile\nollama run ${slug}`;

  return (
    <Card glow={false} className="p-0">
      <section aria-labelledby="run-locally" className="flex flex-col gap-4 p-5">
        <div className="flex items-start gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-xl border border-brand-500/20 bg-brand-50 text-brand-600 [&_svg]:size-[18px]">
            <IconDeviceDesktop />
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <h2 id="run-locally" className="text-base font-semibold text-neutral-900">{t("Run it on my computer")}</h2>
            <p className="text-sm text-neutral-600">
              {t("Your training saved a file that runs on your own computer. Download it, then open it with Ollama or LM Studio.")}
            </p>
          </div>
        </div>

        <div className="flex flex-col gap-2">
          {locations.map((loc) => (
            <a
              key={loc.uri}
              href={loc.uri}
              target="_blank"
              rel="noreferrer"
              className="flex min-w-0 items-center justify-between gap-3 rounded-xl border border-neutral-200 bg-white px-3.5 py-2.5 text-sm transition-colors hover:border-brand-300 hover:bg-brand-50/40"
            >
              <span className="flex min-w-0 items-center gap-2.5">
                <IconDownload className="size-4 shrink-0 text-brand-600" />
                <span className="flex min-w-0 flex-col">
                  <span className="truncate font-semibold text-neutral-900">
                    {loc.source === "hf" ? loc.label : t(loc.label)}
                  </span>
                  <span className="text-xs text-neutral-500">
                    {loc.source === "hf" ? t("Hugging Face") : loc.source === "drive" ? t("Google Drive") : t("File for your own computer")}
                  </span>
                </span>
              </span>
              <IconExternalLink className="size-4 shrink-0 text-neutral-400" />
            </a>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-4 border-t border-neutral-200 pt-4 sm:grid-cols-2">
          <div className="flex min-w-0 flex-col gap-2.5">
            <h3 className="text-sm font-semibold text-neutral-900">Ollama</h3>
            {modelfile ? (
              <>
                <p className="text-xs text-neutral-600">{t("Save this Modelfile in the same folder as the downloaded file:")}</p>
                <CopyBlock text={modelfile} copyLabel={t("Copy Modelfile")} />
                <p className="text-xs text-neutral-600">{t("Then open your terminal in that folder and run:")}</p>
                <CopyBlock text={ollamaCommands} copyLabel={t("Copy Ollama commands")} />
              </>
            ) : (
              <>
                <p className="text-xs text-neutral-600">
                  {t("Download the file and Modelfile into the same folder, then open your terminal there and run:")}
                </p>
                <CopyBlock text={ollamaCommands} copyLabel={t("Copy Ollama commands")} />
              </>
            )}
          </div>

          <div className="flex min-w-0 flex-col gap-2.5">
            <h3 className="text-sm font-semibold text-neutral-900">LM Studio</h3>
            <ol className="flex flex-col gap-2 rounded-xl border border-neutral-200 bg-neutral-50/60 p-3">
              {LM_STUDIO_STEPS.map((step, i) => (
                <li key={step} className="flex gap-2.5 text-xs text-neutral-700">
                  <span className="grid size-5 shrink-0 place-items-center rounded-full bg-brand-600 text-[11px] font-bold text-white">
                    {num(i + 1)}
                  </span>
                  <span className="pt-0.5">{t(step)}</span>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </section>
    </Card>
  );
}
