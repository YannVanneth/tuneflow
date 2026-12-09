"use client";

// A small hand-drawn SVG line chart of the training loss (and the check loss, when there is one). No chart library.

import { motion, useReducedMotion } from "motion/react";
import { useId } from "react";
import { useI18n } from "@/lib/i18n";
import type { MetricPoint } from "@/lib/runs-types";

const W = 560;
const H = 180;
const PAD = { l: 36, r: 12, t: 12, b: 24 };

export function LossChart({ metrics }: { metrics: MetricPoint[] }) {
  const { t, num } = useI18n();
  const still = useReducedMotion();
  const id = useId().replace(/:/g, "");
  const train = metrics.filter((m) => m.loss != null) as (MetricPoint & { loss: number })[];
  const evals = metrics.filter((m) => m.eval_loss != null) as (MetricPoint & { eval_loss: number })[];

  if (train.length < 2 && evals.length === 0) {
    return <p className="text-xs text-neutral-500">{t("The chart appears once training has made some progress.")}</p>;
  }

  const values = [...train.map((m) => m.loss), ...evals.map((m) => m.eval_loss)];
  const steps = metrics.map((m) => m.step);
  const [x0, x1] = [Math.min(...steps), Math.max(...steps)];
  const [lo, hi] = [Math.min(0, ...values), Math.max(...values) * 1.08 || 1];
  const x = (s: number) => PAD.l + ((s - x0) / (x1 - x0 || 1)) * (W - PAD.l - PAD.r);
  const y = (v: number) => PAD.t + (1 - (v - lo) / (hi - lo || 1)) * (H - PAD.t - PAD.b);
  const line = train.map((m, i) => `${i ? "L" : "M"}${x(m.step).toFixed(1)} ${y(m.loss).toFixed(1)}`).join(" ");
  const area = train.length > 1 ? `${line} L${x(train[train.length - 1].step).toFixed(1)} ${y(lo)} L${x(train[0].step).toFixed(1)} ${y(lo)} Z` : "";
  const ticks = [0, 0.5, 1].map((f) => lo + f * (hi - lo));
  const last = train[train.length - 1];

  return (
    <figure className="flex flex-col gap-2">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full"
        aria-label={t("Training loss chart: from {first} to {last}", {
          first: num(train[0]?.loss.toFixed(2) ?? "–"), last: num(last?.loss.toFixed(2) ?? "–"),
        })}>
        <defs>
          <linearGradient id={`fill${id}`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" stopColor="#2f93e0" stopOpacity=".22" />
            <stop offset="1" stopColor="#2f93e0" stopOpacity="0" />
          </linearGradient>
        </defs>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={PAD.l} x2={W - PAD.r} y1={y(v)} y2={y(v)} stroke="#d5e2f2" strokeDasharray="3 4" />
            <text x={PAD.l - 6} y={y(v) + 3} textAnchor="end" fontSize="10" fill="#5b7193">{num(v.toFixed(1))}</text>
          </g>
        ))}
        <text x={PAD.l} y={H - 6} fontSize="10" fill="#5b7193">{num(x0)}</text>
        <text x={W - PAD.r} y={H - 6} fontSize="10" fill="#5b7193" textAnchor="end">{t("step {n}", { n: num(x1) })}</text>
        {area && <motion.path d={area} fill={`url(#fill${id})`} initial={still ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.4 }} />}
        {train.length > 1 && (
          <motion.path d={line} fill="none" stroke="#1b74c2" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"
            initial={still ? false : { pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.9, ease: "easeOut" }} />
        )}
        {last && <circle cx={x(last.step)} cy={y(last.loss)} r="3.5" fill="#1b74c2" stroke="#fff" strokeWidth="1.5" />}
        {evals.map((m) => (
          <circle key={m.step} cx={x(m.step)} cy={y(m.eval_loss)} r="4" fill="#ff8a6b" stroke="#fff" strokeWidth="1.5" />
        ))}
      </svg>
      <figcaption className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-neutral-500">
        <span className="inline-flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-brand-600" />{t("Training loss (lower is better)")}</span>
        {evals.length > 0 && <span className="inline-flex items-center gap-1.5"><span className="size-2 rounded-full bg-accent-400" />{t("Check loss")}</span>}
      </figcaption>
    </figure>
  );
}
