"use client";

// Admin → Settings: every group from the setup wizard, one card each, using the same forms in "edit" mode.

import { IconAlertTriangle, IconDownload } from "@tabler/icons-react";
import { useEffect, useState } from "react";
import { Badge, Card, PAGE, PageHeader, Spinner, KmSub } from "@/components/kit";
import { SettingsForm, type FieldDef, type StepProps } from "@/components/settings-form";
import { DefaultsStep } from "@/app/setup/steps/defaults";
import { GoogleStep } from "@/app/setup/steps/google";
import { HuggingFaceStep } from "@/app/setup/steps/huggingface";
import { STEPS } from "@/app/setup/steps/index";
import { LlmStep } from "@/app/setup/steps/llm";
import { PublicUrlStep } from "@/app/setup/steps/public-url";
import { VastStep } from "@/app/setup/steps/vast";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { GroupName, SettingsResponse } from "@/lib/types";

const TELEGRAM_FIELDS: FieldDef[] = [
  { name: "bot_token", label: "Telegram bot token", km: "សោ Telegram bot", kind: "secret", required: true },
];

function TelegramStep(props: StepProps) {
  const { t } = useI18n();
  return (
    <SettingsForm group="telegram" fields={TELEGRAM_FIELDS} testable {...props}>
      <p className="text-xs text-neutral-500">
        {t("In Telegram, talk to @BotFather, send /newbot, copy the token")}
      </p>
    </SettingsForm>
  );
}

const EXTRA_META: Partial<Record<GroupName, { title: string; km: string; description: string; optional?: boolean }>> = {
  telegram: {
    title: "Telegram",
    km: "តេឡេក្រាម",
    description: "Lets your team receive training alerts on Telegram. You can add this later.",
    optional: true,
  },
};

const SECTIONS: { group: GroupName; Form: (p: StepProps) => React.ReactNode }[] = [
  { group: "public_url", Form: PublicUrlStep },
  { group: "vast", Form: VastStep },
  { group: "llm", Form: LlmStep },
  { group: "google", Form: GoogleStep },
  { group: "huggingface", Form: HuggingFaceStep },
  { group: "telegram", Form: TelegramStep },
  { group: "defaults", Form: DefaultsStep },
];

function Section({ group, children, connected }: { group: GroupName; children: React.ReactNode; connected: boolean }) {
  const { t } = useI18n();
  const meta = EXTRA_META[group] ?? STEPS.find((s) => s.id === group)!;
  return (
    <section aria-label={meta.title}>
      <Card>
        <header className="mb-4 flex items-start justify-between gap-3">
          <div className="flex min-w-0 flex-col gap-0.5">
            <h2 className="text-base font-semibold">{t(meta.title)}</h2>
            <KmSub className="text-[11px] text-neutral-500">{meta.km}</KmSub>
            <p className="text-[13px] text-neutral-500">{t(meta.description)}</p>
          </div>
          {group !== "defaults" && (
            connected ? <Badge tone="done">{t("Connected")}</Badge> : <Badge tone={meta.optional ? "neutral" : "review"}>{t("Not set up")}</Badge>
          )}
        </header>
        {children}
      </Card>
    </section>
  );
}

export default function SettingsPage() {
  const { t } = useI18n();
  const [data, setData] = useState<SettingsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<SettingsResponse>("/api/settings").then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : t("Settings could not be loaded. Please try again.")));
  }, [t]);

  return (
    <div className={PAGE.form}>
      <PageHeader title={t("Settings")} description={t("Connections and spending limits for your whole team. Keys are stored encrypted and never shown again.")} />
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {!data && !error && <div className="grid place-items-center py-16 text-brand-600"><Spinner /></div>}
      {data && SECTIONS.map(({ group, Form }) => (
        <Section key={group} group={group} connected={data.status[group]}>
          <Form mode="edit" initial={data.groups[group]} onSaved={setData} />
        </Section>
      ))}
      {data && (
        <section aria-label={t("Backup key")}>
          <Card>
            <div className="flex flex-col gap-3">
              <div className="flex flex-col gap-0.5">
                <h2 className="text-base font-semibold">{t("Backup key")}</h2>
                <KmSub className="text-[11px] text-neutral-500">សោបម្រុងទុក</KmSub>
              </div>
              <p className="flex gap-2 rounded-lg border border-amber-500/30 bg-amber-50 px-3 py-2.5 text-[13px] text-amber-900">
                <IconAlertTriangle size={17} className="mt-0.5 shrink-0 text-amber-600" />
                <span>{t("This file unlocks every saved key. Keep it somewhere safe and private. If this server is lost, you need it together with the database to get your keys back; without it you will have to paste them again.")}</span>
              </p>
              <a href="/api/admin/backup-key" download
                className="inline-flex h-9 items-center gap-2 self-start rounded-lg border border-neutral-200 bg-white px-3.5 text-sm font-semibold hover:bg-neutral-50 [&_svg]:size-4">
                <IconDownload />{t("Download backup key")}
              </a>
            </div>
          </Card>
        </section>
      )}
    </div>
  );
}
