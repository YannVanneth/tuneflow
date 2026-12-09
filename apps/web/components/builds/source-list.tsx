"use client";

// The files and web pages added so far, each with a status chip: uploading with its progress, Reading…,
// Ready · 42 pages, or the plain reason it couldn't be read (two lines at most; the rest as a tooltip). Every row
// can be removed. A long list shows the first 8 (problems first) with "Show all 40".

import { IconAlertTriangle, IconFileText, IconTrash, IconWorld } from "@tabler/icons-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { Badge, IconButton, Progress, Spinner } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { SourceOut } from "@/lib/builds-types";
import { sourceBusy, sourceChip } from "./format";

/** How many files show before "Show all". */
export const COLLAPSE_AFTER = 8;

/** A file on its way up to the server (not a source yet). */
export type Upload = { key: string; name: string; progress: number; error: string | null };

export function SourceList({ sources, uploads, onRemove, onDismissUpload, removing, locked }: {
  sources: SourceOut[]; uploads: Upload[]; onRemove: (id: string) => void;
  onDismissUpload?: (key: string) => void; removing?: string | null;
  /** Examples are being made or are made: files can't change any more. */
  locked?: boolean;
}) {
  const { t, num } = useI18n();
  const still = useReducedMotion();
  const [all, setAll] = useState(false);
  if (sources.length === 0 && uploads.length === 0) return null;
  const enter = still ? false : { opacity: 0, y: 8 };
  const total = sources.length + uploads.length;
  const collapsed = !all && total > COLLAPSE_AFTER;
  // Problems first, so a collapsed list never hides a file that needs attention.
  const ordered = collapsed ? [...sources].sort((a, b) => Number(b.status === "failed") - Number(a.status === "failed")) : sources;
  const shownUploads = collapsed ? uploads.slice(0, COLLAPSE_AFTER) : uploads;
  const shownSources = collapsed ? ordered.slice(0, Math.max(0, COLLAPSE_AFTER - shownUploads.length)) : sources;

  return (
    <div className="flex flex-col gap-2">
    <ul aria-label={t("Your files")} className="flex flex-col divide-y divide-neutral-200 overflow-hidden rounded-xl border border-neutral-200 bg-white">
      <AnimatePresence initial={false}>
        {shownUploads.map((u) => (
          <motion.li key={u.key} aria-label={u.name} layout initial={enter} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="flex flex-col gap-2 px-3.5 py-3">
            <div className="flex items-center gap-3">
              <FileIcon url={false} failed={!!u.error} />
              <span className="min-w-0 flex-1 truncate text-sm font-medium text-neutral-800" title={u.name}>{u.name}</span>
              {u.error
                ? <Badge tone="error">{t("Couldn't add it")}</Badge>
                : <span className="text-xs font-semibold text-brand-700 tabular-nums">{t("Uploading… {p}%", { p: num(Math.round(u.progress * 100)) })}</span>}
              {u.error && onDismissUpload && (
                <IconButton label={t("Remove {name}", { name: u.name })} onClick={() => onDismissUpload(u.key)}><IconTrash /></IconButton>
              )}
            </div>
            {u.error ? <Problem>{u.error}</Problem> : <Progress value={u.progress} />}
          </motion.li>
        ))}
        {shownSources.map((s) => {
          const chip = sourceChip(s, t, num);
          return (
            <motion.li key={s.id} aria-label={s.name} layout initial={enter} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, height: 0 }}
              className={cn("flex flex-col gap-2 px-3.5 py-3", s.status === "failed" && "bg-red-50/40")}>
              <div className="flex items-center gap-3">
                <FileIcon url={s.kind === "url"} failed={s.status === "failed"} />
                <span className="min-w-0 flex-1 truncate text-sm font-medium text-neutral-800" title={s.name}>{s.name}</span>
                <Badge tone={chip.tone}>
                  {sourceBusy(s) && <span className="size-1.5 animate-shimmer rounded-full bg-current" />}
                  {chip.label}
                </Badge>
                {!locked && (
                  removing === s.id
                    ? <span className="grid size-8 place-items-center text-neutral-400"><Spinner /></span>
                    : <IconButton label={t("Remove {name}", { name: s.name })} onClick={() => onRemove(s.id)}
                        className="hover:bg-red-50 hover:text-red-600"><IconTrash /></IconButton>
                )}
              </div>
              {s.status === "failed" && s.error && <Problem>{t(s.error)}</Problem>}
            </motion.li>
          );
        })}
      </AnimatePresence>
    </ul>
    {total > COLLAPSE_AFTER && (
      <button type="button" onClick={() => setAll((a) => !a)} aria-expanded={all}
        className="self-start rounded-md px-1.5 py-1 text-xs font-semibold text-brand-700 hover:bg-brand-50">
        {all ? t("Show fewer") : t("Show all {n}", { n: num(total) })}
      </button>
    )}
    </div>
  );
}

function FileIcon({ url, failed }: { url: boolean; failed: boolean }) {
  return (
    <span className={cn("grid size-8 shrink-0 place-items-center rounded-lg [&_svg]:size-[17px]",
      failed ? "bg-red-500/10 text-red-600" : "bg-brand-500/10 text-brand-600")}>
      {url ? <IconWorld /> : <IconFileText />}
    </span>
  );
}

function Problem({ children }: { children: string }) {
  return (
    <div className="flex items-start gap-1.5 pl-11 text-[13px] text-red-700">
      <IconAlertTriangle size={15} className="mt-0.5 shrink-0" />
      <p className="line-clamp-2 min-w-0 [overflow-wrap:anywhere]" title={children}>{children}</p>
    </div>
  );
}
