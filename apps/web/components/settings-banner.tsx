"use client";

// An amber notice while Vast.ai or the AI provider is not connected yet. Admins get a link to Settings; members are
// told to ask their admin. Looks again whenever a settings group is saved.

import { IconAlertTriangle, IconArrowRight } from "@tabler/icons-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { SETTINGS_SAVED_EVENT, type GroupStatus, type Role } from "@/lib/types";
import { KmSub } from "@/components/kit";

const NEEDED: { group: "vast" | "llm"; message: string; km: string }[] = [
  { group: "vast", message: "Connect Vast.ai to start training", km: "ភ្ជាប់ Vast.ai ដើម្បីចាប់ផ្តើមបង្វឹក" },
  { group: "llm", message: "Connect an AI provider to create training examples", km: "ភ្ជាប់អ្នកផ្តល់សេវា AI ដើម្បីបង្កើតឧទាហរណ៍បង្វឹក" },
];

export function SettingsBanner({ role, className }: { role: Role; className?: string }) {
  const { t } = useI18n();
  const [status, setStatus] = useState<GroupStatus | null>(null);

  useEffect(() => {
    let live = true;
    const load = () => api<GroupStatus>("/api/settings/status").then((s) => live && setStatus(s)).catch(() => {});
    load();
    window.addEventListener(SETTINGS_SAVED_EVENT, load);
    return () => { live = false; window.removeEventListener(SETTINGS_SAVED_EVENT, load); };
  }, []);

  const missing = status ? NEEDED.filter((n) => status[n.group] === false) : [];
  if (!missing.length) return null;

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      {missing.map((n) => (
        <div key={n.group} role="status"
          className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-amber-500/30 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <IconAlertTriangle size={18} className="shrink-0 text-amber-600" />
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="font-semibold">{t(n.message)}</span>
            <KmSub className="text-[11px] text-amber-800/80">{n.km}</KmSub>
          </span>
          {role === "admin" ? (
            <Link href="/admin/settings" className="inline-flex items-center gap-1 rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-amber-900 shadow-sm ring-1 ring-amber-500/30 hover:bg-amber-100">
              {t("Open settings")}<IconArrowRight size={14} />
            </Link>
          ) : (
            <span className="text-xs font-medium text-amber-800">{t("Ask your admin to connect it.")}</span>
          )}
        </div>
      ))}
    </div>
  );
}
