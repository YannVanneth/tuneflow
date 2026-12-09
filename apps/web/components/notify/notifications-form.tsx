"use client";

import { IconAlertTriangle, IconDeviceFloppy, IconInfoCircle } from "@tabler/icons-react";
import { useEffect, useState } from "react";
import { Button, Card, Field, Input, Spinner, SwitchRow, useToast } from "@/components/kit";
import { TestButton } from "@/components/test-button";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { TestResult } from "@/lib/types";
import { ChannelPicker } from "./channel-picker";
import type { NotifyChannel, NotifyPrefs } from "./types";

const CHANNEL_GUIDE: Record<Exclude<NotifyChannel, "none">, {
  instruction: string;
  fieldLabel: string;
  placeholder: string;
  inputType: "password" | "text";
}> = {
  discord: {
    instruction: "In Discord: Server settings → Integrations → Webhooks → New webhook → Copy URL",
    fieldLabel: "Discord webhook URL",
    placeholder: "https://discord.com/api/webhooks/...",
    inputType: "password",
  },
  telegram: {
    instruction: "Start a chat with your team's Telegram bot, then paste your chat ID below.",
    fieldLabel: "Telegram chat ID",
    placeholder: "123456789",
    inputType: "text",
  },
  webhook: {
    instruction: "Paste any https:// address that accepts a JSON POST request.",
    fieldLabel: "Webhook URL",
    placeholder: "https://example.com/webhook",
    inputType: "password",
  },
};

export function NotificationsForm() {
  const { t } = useI18n();
  const { toast } = useToast();
  const [loaded, setLoaded] = useState<NotifyPrefs | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [channel, setChannel] = useState<NotifyChannel>("none");
  const [target, setTarget] = useState("");
  const [onDone, setOnDone] = useState(true);
  const [onFailed, setOnFailed] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api<NotifyPrefs>("/api/me/notifications")
      .then((prefs) => {
        if (!alive) return;
        setLoaded(prefs);
        setChannel(prefs.channel);
        setOnDone(prefs.on_done);
        setOnFailed(prefs.on_failed);
      })
      .catch((e) => {
        if (!alive) return;
        setLoadError(
          e instanceof ApiError
            ? e.message
            : t("Notification settings could not be loaded. Please try again."),
        );
      });
    return () => { alive = false; };
  }, [t]);

  if (loadError) {
    return <p role="alert" className="text-sm font-medium text-red-600">{loadError}</p>;
  }
  if (!loaded) {
    return <div className="grid place-items-center py-16 text-brand-600"><Spinner /></div>;
  }

  const sameChannelSaved = loaded.channel === channel && loaded.target.is_set;
  const guide = channel === "none" ? null : CHANNEL_GUIDE[channel];

  const handleChannelChange = (next: NotifyChannel) => {
    setChannel(next);
    setTarget("");
    setSaveError(null);
  };

  const save = async () => {
    setSaving(true);
    setSaveError(null);
    try {
      const payload: {
        channel: NotifyChannel;
        target?: string;
        on_done: boolean;
        on_failed: boolean;
      } = {
        channel,
        on_done: onDone,
        on_failed: onFailed,
      };
      if (channel !== "none" && target.trim()) {
        payload.target = target.trim();
      }
      const next = await api<NotifyPrefs>("/api/me/notifications", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setLoaded(next);
      setChannel(next.channel);
      setTarget("");
      setOnDone(next.on_done);
      setOnFailed(next.on_failed);
      toast(t("Saved."), "ok");
    } catch (e) {
      setSaveError(e instanceof ApiError ? e.message : t("Saving did not work. Please try again."));
    } finally {
      setSaving(false);
    }
  };

  const test = () =>
    api<TestResult>("/api/me/notifications/test", {
      method: "POST",
      body: JSON.stringify({
        channel,
        ...(target.trim() ? { target: target.trim() } : {}),
      }),
    });

  return (
    <Card>
      <form
        className="flex flex-col gap-5"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
        noValidate
      >
        <div className="flex flex-col gap-2">
          <span className="text-[13px] font-semibold text-neutral-700">{t("Where should we message you?")}</span>
          <ChannelPicker value={channel} onChange={handleChannelChange} />
        </div>

        {guide && (
          <div className="flex flex-col gap-4 border-t border-neutral-200 pt-4">
            <p className="flex items-start gap-2 rounded-lg border border-brand-200 bg-brand-50/50 px-3 py-2.5 text-[13px] text-neutral-700">
              <IconInfoCircle size={17} className="mt-0.5 shrink-0 text-brand-600" />
              <span>{t(guide.instruction)}</span>
            </p>

            {channel === "telegram" && !loaded.telegram_configured && (
              <p className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-50 px-3 py-2.5 text-[13px] text-amber-900">
                <IconAlertTriangle size={17} className="mt-0.5 shrink-0 text-amber-600" />
                <span>{t("Your admin has not added a Telegram bot token in Settings yet.")}</span>
              </p>
            )}

            <Field
              label={t(guide.fieldLabel)}
              hint={
                sameChannelSaved
                  ? t("Already saved. Leave this blank to keep it, or paste a new one.")
                  : undefined
              }
            >
              <Input
                type={guide.inputType}
                autoComplete="new-password"
                spellCheck={false}
                value={target}
                placeholder={sameChannelSaved ? "••••••••" : guide.placeholder}
                onChange={(e) => setTarget(e.target.value)}
              />
            </Field>

            <div className="flex flex-col gap-2.5">
              <SwitchRow
                title={t("When it finishes")}
                hint={t("Send a message when your trained model is ready.")}
                checked={onDone}
                onChange={setOnDone}
              />
              <SwitchRow
                title={t("When it fails")}
                hint={t("Send a message if a training stops with an error.")}
                checked={onFailed}
                onChange={setOnFailed}
              />
            </div>
          </div>
        )}

        {saveError && <p role="alert" className="text-[13px] font-medium text-red-600">{saveError}</p>}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-4">
          <TestButton onTest={test} disabled={channel === "none"} />
          <Button type="submit" variant="primary" loading={saving}>
            <IconDeviceFloppy />
            {t("Save")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
