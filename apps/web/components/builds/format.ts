// Plain-words helpers for making training examples from files: file checks, status words, time and counts.

import { ALLOWED_EXTENSIONS, type BuildOut, type BuildStatus, MAX_SOURCE_BYTES, type SourceOut } from "@/lib/builds-types";

type T = (en: string, vars?: Record<string, string | number | null | undefined>) => string;
type Num = (n: number | string) => string;
const plain: T = (en, vars) => en.replace(/\{(\w+)\}/g, (m, k: string) => (vars && k in vars ? String(vars[k] ?? "") : m));

/** Why a file can't be added, checked before uploading (the API checks again); null when it's fine. */
export function fileProblem(file: { name: string; size: number }): string | null {
  const name = file.name.toLowerCase();
  if (!ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext))) {
    return "This kind of file can't be read. Use PDF, Word (.docx), Excel (.xlsx), CSV, text or web pages.";
  }
  if (file.size > MAX_SOURCE_BYTES) return "This file is too big. Files can be up to 50 MB.";
  return null;
}

/** "about 6 minutes", "about 1.5 hours". */
export function minutesInWords(minutes: number, t: T = plain, num: Num = String): string {
  if (!Number.isFinite(minutes) || minutes < 1) return t("less than a minute");
  const m = Math.round(minutes);
  if (m === 1) return t("about 1 minute");
  if (m < 60) return t("about {n} minutes", { n: num(m) });
  const h = Math.round((minutes / 60) * 2) / 2;
  return h === 1 ? t("about 1 hour") : t("about {n} hours", { n: num(h) });
}

/** 1,200 with Khmer digits in Khmer. */
export const count = (n: number, num: Num = String) => num(n.toLocaleString("en-US"));

export const sourceBusy = (s: SourceOut) => s.status === "pending" || s.status === "extracting";

/** True while the page should keep asking the server for news: a file is being read or examples are being written. */
export function isBusy(b: BuildOut): boolean {
  if (b.status === "generating" || b.status === "extracting") return true;
  // Once examples are made (or making them stopped), the files no longer change.
  if (b.status === "reviewing" || b.status === "failed") return false;
  return b.sources.some(sourceBusy);
}

export type Tone = "neutral" | "running" | "review" | "done" | "error" | "brand";

export function buildBadge(status: BuildStatus): { label: string; tone: Tone } {
  switch (status) {
    case "draft": return { label: "Adding files", tone: "neutral" };
    case "extracting": return { label: "Reading files", tone: "running" };
    case "ready": return { label: "Ready to make examples", tone: "brand" };
    case "generating": return { label: "Writing examples", tone: "running" };
    case "reviewing": return { label: "Ready to check", tone: "review" };
    case "failed": return { label: "Didn't finish", tone: "error" };
  }
}

/** The status chip of one file or web page. */
export function sourceChip(s: SourceOut, t: T = plain, num: Num = String): { label: string; tone: Tone } {
  if (sourceBusy(s)) return { label: t("Reading…"), tone: "running" };
  if (s.status === "failed") return { label: t("Couldn't read it"), tone: "error" };
  if (s.n_pages) return { label: s.n_pages === 1 ? t("Ready · 1 page") : t("Ready · {n} pages", { n: count(s.n_pages, num) }), tone: "done" };
  return { label: t("Ready"), tone: "done" };
}

/** How many examples a generating build is aiming for: the saved target, else worked out from the progress so far. */
export function aimFor(b: BuildOut): number | null {
  if (b.target_examples) return b.target_examples;
  if (b.progress && b.progress > 0 && b.n_examples > 0) return Math.round(b.n_examples / b.progress);
  return null;
}
