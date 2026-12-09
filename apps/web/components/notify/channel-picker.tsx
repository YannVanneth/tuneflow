"use client";

import { IconBellOff, IconBrandDiscord, IconBrandTelegram, IconWebhook } from "@tabler/icons-react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { NotifyChannel } from "./types";

const CHANNELS: {
  id: NotifyChannel;
  label: string;
  hint: string;
  Icon: React.ComponentType<{ size?: number; className?: string }>;
}[] = [
  { id: "none", label: "Off", hint: "Don't send notifications", Icon: IconBellOff },
  { id: "discord", label: "Discord", hint: "Post in a Discord channel", Icon: IconBrandDiscord },
  { id: "telegram", label: "Telegram", hint: "Send a Telegram message", Icon: IconBrandTelegram },
  { id: "webhook", label: "Webhook", hint: "Send to any https:// address", Icon: IconWebhook },
];

export function ChannelPicker({
  value,
  onChange,
}: {
  value: NotifyChannel;
  onChange: (channel: NotifyChannel) => void;
}) {
  const { t } = useI18n();
  return (
    <div role="radiogroup" aria-label={t("Notification channel")} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
      {CHANNELS.map(({ id, label, hint, Icon }) => {
        const active = value === id;
        return (
          <button
            key={id}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(id)}
            className={cn(
              "flex items-start gap-3 rounded-xl border p-3 text-left transition-all",
              active
                ? "border-brand-500 bg-brand-50/50 ring-2 ring-brand-500/20"
                : "border-neutral-200 bg-white hover:border-neutral-300 hover:bg-neutral-50",
            )}
          >
            <span
              className={cn(
                "grid size-9 shrink-0 place-items-center rounded-lg border",
                active
                  ? "border-brand-500/30 bg-brand-600 text-white"
                  : "border-neutral-200 bg-neutral-50 text-neutral-600",
              )}
            >
              <Icon size={18} />
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-semibold text-neutral-900">{t(label)}</span>
              <span className="block text-xs text-neutral-500">{t(hint)}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
