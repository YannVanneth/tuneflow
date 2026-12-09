"use client";

// A big drop zone for many files at once, and a small "Add a web page" row underneath.

import { IconFilePlus, IconLink, IconPlus, IconUpload } from "@tabler/icons-react";
import { useRef, useState } from "react";
import { Button, Input } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { ALLOWED_EXTENSIONS } from "@/lib/builds-types";

export function SourceDrop({ onFiles, compact }: { onFiles: (files: File[]) => void; compact?: boolean }) {
  const { t } = useI18n();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const choose = () => input.current?.click();

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); const fs = Array.from(e.dataTransfer.files ?? []); if (fs.length) onFiles(fs); }}
      className={cn("blueprint-grid flex flex-col items-center gap-3 rounded-xl border-2 border-dashed text-center transition-colors",
        compact ? "px-5 py-5 sm:flex-row sm:text-left" : "px-6 py-10",
        over ? "border-brand-500 bg-brand-100/70" : "border-brand-300 bg-brand-50/50")}
    >
      <div className="relative shrink-0">
        <div aria-hidden className="absolute -inset-3 rounded-full bg-brand-500/15 blur-xl" />
        <div className={cn("relative grid place-items-center rounded-2xl border border-brand-500/20 bg-white text-brand-600 shadow-sm",
          compact ? "size-10" : "size-14")}>
          {over ? <IconFilePlus size={compact ? 20 : 26} /> : <IconUpload size={compact ? 20 : 26} />}
        </div>
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <p className="text-sm font-semibold text-neutral-800">
          {compact ? t("Drop more files here") : t("Drag your documents here, as many as you like")}
        </p>
        <p className="text-xs text-neutral-500">{t("PDF, Word, Excel, CSV, text or web pages. Up to 50 MB each.")}</p>
      </div>
      <Button variant={compact ? "secondary" : "primary"} onClick={choose}><IconPlus />{t("Choose files")}</Button>
      <input ref={input} type="file" multiple accept={ALLOWED_EXTENSIONS.join(",")} aria-label={t("Choose files")} className="sr-only"
        onChange={(e) => { const fs = Array.from(e.target.files ?? []); if (fs.length) onFiles(fs); e.target.value = ""; }} />
    </div>
  );
}

export function AddUrl({ onAdd }: { onAdd: (url: string) => Promise<string | null> }) {
  const { t } = useI18n();
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    let u = url.trim();
    if (!u) return;
    if (!/^https?:\/\//i.test(u)) u = `https://${u}`;
    try { new URL(u); } catch { return setError(t("That doesn't look like a web address. It should look like https://example.com/page.")); }
    setBusy(true);
    setError(null);
    const problem = await onAdd(u);
    setBusy(false);
    if (problem) setError(problem);
    else setUrl("");
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-1.5">
      <label htmlFor="build-url" className="flex items-center gap-1.5 text-[13px] font-semibold text-neutral-700">
        <IconLink size={15} className="text-brand-600" />{t("Add a web page")}
      </label>
      <div className="flex gap-2">
        <Input id="build-url" type="text" inputMode="url" value={url} placeholder="https://example.com/faq"
          onChange={(e) => { setUrl(e.target.value); setError(null); }} />
        <Button type="submit" loading={busy} disabled={!url.trim()} className="h-10">{t("Add page")}</Button>
      </div>
      {error
        ? <p role="alert" className="text-xs font-medium text-red-600">{error}</p>
        : <p className="text-xs text-neutral-500">{t("We read the text of the page, like a help centre or an FAQ.")}</p>}
    </form>
  );
}
