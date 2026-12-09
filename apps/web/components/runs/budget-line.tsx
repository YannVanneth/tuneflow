"use client";

// The budget explained once, in dollars: "Your monthly budget: $20.00, $12.50 left · One training can spend up to
// $5.00 (set by your admin)". Shows nothing until the limits are known (or outside the app shell).

import { IconCoin } from "@tabler/icons-react";
import { useContext } from "react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { SessionCtx } from "@/lib/session";
import { money } from "./format";
import { useRunLimits } from "./use-run-limits";

export function BudgetLine({ className }: { className?: string }) {
  const { t, num } = useI18n();
  const session = useContext(SessionCtx);
  const limits = useRunLimits();
  if (!session || !limits || typeof limits.remaining_budget_usd !== "number" || typeof limits.run_max_spend_usd !== "number") return null;
  return (
    <p className={cn("flex items-start gap-1.5 text-xs text-neutral-500", className)}>
      <IconCoin size={14} className="mt-px shrink-0 text-brand-600" />
      <span>
        {t("Your monthly budget: {budget}, {left} left · One training can spend up to {cap} (set by your admin)", {
          budget: money(session.user.monthly_budget_usd, num), left: money(limits.remaining_budget_usd, num),
          cap: money(limits.run_max_spend_usd, num),
        })}
      </span>
    </p>
  );
}
