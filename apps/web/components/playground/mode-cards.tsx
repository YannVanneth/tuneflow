"use client";

import { IconBolt, IconClock, IconCpu, IconInfoCircle } from "@tabler/icons-react";
import { Badge, Button, Card } from "@/components/kit";
import { money } from "@/components/runs/format";
import { useI18n } from "@/lib/i18n";
import type { PlaygroundMode, PlaygroundStatus } from "./types";

interface ModeCardsProps {
  status: PlaygroundStatus;
  starting: PlaygroundMode | null;
  onStart: (mode: PlaygroundMode) => void;
}

export function ModeCards({ status, starting, onStart }: ModeCardsProps) {
  const { t, num } = useI18n();
  const { cpu, gpu } = status;
  const priceText = gpu.price_usd != null ? money(gpu.price_usd, num) : "";

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {/* Option A: Free chat on this server's CPU */}
      <Card className="flex flex-col justify-between gap-4 p-5">
        <div className="flex flex-col gap-3">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="grid size-9 shrink-0 place-items-center rounded-xl border border-brand-500/20 bg-brand-50 text-brand-600">
                <IconCpu className="size-[18px]" />
              </span>
              <div>
                <h2 className="text-base font-semibold text-neutral-900">{t("Free chat")}</h2>
                <p className="text-xs text-neutral-500">{t("Runs on this server")}</p>
              </div>
            </div>
            <Badge className="bg-emerald-500/10 text-emerald-700">{t("Free")}</Badge>
          </div>

          {cpu.available ? (
            <p className="text-sm leading-relaxed text-neutral-600">
              {t(
                "Chat for free on this server. Replies are a bit slower, and it stops automatically after {minutes} minutes of no messages.",
                { minutes: num(cpu.idle_minutes) },
              )}
            </p>
          ) : (
            <div
              role="note"
              className="flex items-start gap-2 rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2.5 text-sm text-neutral-600"
            >
              <IconInfoCircle className="mt-0.5 size-4 shrink-0 text-neutral-400" />
              <span>{t(cpu.reason ?? "Free chat is not available for this AI.")}</span>
            </div>
          )}

          {cpu.available && cpu.busy && (
            <p
              role="status"
              className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800"
            >
              <IconClock className="size-4 shrink-0" />
              <span>{t("Someone else is chatting, wait a moment.")}</span>
            </p>
          )}
        </div>

        {cpu.available && (
          <div className="border-t border-neutral-200 pt-3">
            <Button
              type="button"
              variant="primary"
              className="w-full"
              loading={starting === "cpu"}
              disabled={starting !== null || cpu.busy}
              onClick={() => onStart("cpu")}
            >
              {t("Start free chat")}
            </Button>
          </div>
        )}
      </Card>

      {/* Option B: Fast chat on a rented GPU (up to 15 min) */}
      <Card className="flex flex-col justify-between gap-4 p-5">
        <div className="flex flex-col gap-3">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="grid size-9 shrink-0 place-items-center rounded-xl border border-brand-500/20 bg-brand-50 text-brand-600">
                <IconBolt className="size-[18px]" />
              </span>
              <div>
                <h2 className="text-base font-semibold text-neutral-900">{t("Fast chat (GPU)")}</h2>
                <p className="text-xs text-neutral-500">
                  {t("Up to {minutes} minutes, auto-stops", { minutes: num(gpu.max_minutes) })}
                </p>
              </div>
            </div>
            {gpu.price_usd != null && (
              <Badge className="bg-brand-500/10 text-brand-700 tabular-nums">
                {t("Up to {price}", { price: priceText })}
              </Badge>
            )}
          </div>

          {gpu.available ? (
            <>
              <p className="text-sm leading-relaxed text-neutral-600">
                {t(
                  "Rents a fast computer for up to {minutes} minutes. You only pay while it is on, and you can stop any time.",
                  { minutes: num(gpu.max_minutes) },
                )}
              </p>
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-neutral-200 bg-neutral-50/70 px-3 py-2 text-xs text-neutral-600">
                <span>
                  {gpu.gpu_name ? gpu.gpu_name : t("Rented computer")}
                </span>
                <span className="tabular-nums">
                  {t("Your remaining budget: {budget}", {
                    budget: money(gpu.available_budget_usd, num),
                  })}
                </span>
              </div>
              {gpu.over_budget && (
                <p
                  role="alert"
                  className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800"
                >
                  {t(gpu.reason ?? "Starting fast chat would go over your monthly budget.")}
                </p>
              )}
              {!gpu.can_start && (
                <p
                  role="note"
                  className="rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 text-xs text-neutral-600"
                >
                  {t("Only the person who ran this training can start a paid GPU chat.")}
                </p>
              )}
            </>
          ) : (
            <div
              role="note"
              className="flex items-start gap-2 rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2.5 text-sm text-neutral-600"
            >
              <IconInfoCircle className="mt-0.5 size-4 shrink-0 text-neutral-400" />
              <span>{t(gpu.reason ?? "Fast chat is not available right now.")}</span>
            </div>
          )}
        </div>

        {gpu.available && gpu.price_usd != null && (
          <div className="border-t border-neutral-200 pt-3">
            <Button
              type="button"
              variant={cpu.available ? "secondary" : "primary"}
              className="w-full"
              loading={starting === "gpu"}
              disabled={starting !== null || !gpu.can_start || gpu.over_budget}
              onClick={() => onStart("gpu")}
            >
              {t("Start fast chat ({price})", { price: priceText })}
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
}
