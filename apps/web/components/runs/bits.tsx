"use client";

// Small shared pieces for the runs pages: a link styled as a button, the status badge and the spend meter.

import Link from "next/link";
import { motion, useReducedMotion } from "motion/react";
import { Badge } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { RunPhase } from "@/lib/runs-types";
import { isFinal, money, statusBadge } from "./format";

/** A link that looks like the kit's primary/secondary Button (a real <a>, so it can open in a new tab). */
export function LinkButton({ href, variant = "primary", className, children }: {
  href: string; variant?: "primary" | "secondary" | "ghost"; className?: string; children: React.ReactNode;
}) {
  return (
    <Link href={href} className={cn(
      "inline-flex h-9 shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-lg px-3.5 text-sm font-semibold transition-colors [&_svg]:size-4",
      variant === "primary" && "bg-brand-600 text-white shadow-sm shadow-brand-900/30 hover:bg-brand-700",
      variant === "secondary" && "border border-neutral-200 bg-white hover:bg-neutral-50",
      variant === "ghost" && "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900",
      className)}>
      {children}
    </Link>
  );
}

export function StatusBadge({ status }: { status: RunPhase }) {
  const { t } = useI18n();
  const { label, tone } = statusBadge(status);
  return (
    <Badge tone={tone}>
      {!isFinal(status) && status !== "queued" && <span className="size-1.5 animate-shimmer rounded-full bg-current" />}
      {t(label)}
    </Badge>
  );
}

/** "$0.14 of $2.00" with a thin meter that turns amber near the limit. */
export function SpendMeter({ spent, cap, suffix, className }: { spent: number; cap: number; suffix?: string; className?: string }) {
  const { t, num } = useI18n();
  const still = useReducedMotion();
  const share = cap > 0 ? Math.min(1, spent / cap) : 0;
  const near = share >= 0.8;
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <p className="text-sm tabular-nums text-neutral-700">
        {t(suffix ?? "{spent} of {cap}", { spent: money(spent, num), cap: money(cap, num) })}
      </p>
      <div className="h-1 overflow-hidden rounded-full bg-neutral-200" aria-hidden>
        <motion.div className={cn("h-full rounded-full", near ? "bg-amber-500" : "bg-emerald-500")}
          initial={false} animate={{ width: `${Math.max(2, share * 100)}%` }} transition={{ duration: still ? 0 : 0.5 }} />
      </div>
    </div>
  );
}
