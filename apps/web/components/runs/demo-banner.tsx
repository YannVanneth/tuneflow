"use client";

// A small calm note while GPU demo mode is on (docker-compose.demo.yml): nothing real is rented or charged.

import { IconFlask } from "@tabler/icons-react";
import { useI18n } from "@/lib/i18n";

export function DemoBanner({ on }: { on: boolean | undefined }) {
  const { t } = useI18n();
  if (!on) return null;
  return (
    <p role="note" data-testid="demo-banner"
      className="flex items-center gap-2 rounded-xl border border-brand-500/20 bg-brand-50 px-3.5 py-2.5 text-[13px] font-medium text-brand-800">
      <IconFlask className="size-4 shrink-0 text-brand-600" />
      {t("Demo mode: no real GPU is rented and nothing is charged.")}
    </p>
  );
}
