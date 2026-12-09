"use client";

import { useState } from "react";
import { Badge, Button, Card } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { CompareRow, CompareVote } from "./types";

const COLLAPSE_CHARS = 360;

function AnswerPane({
  label,
  text,
  tone,
}: {
  label: string;
  text: string;
  tone: "before" | "after";
}) {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const isLong = text.length > COLLAPSE_CHARS;
  const shown = isLong && !expanded ? `${text.slice(0, COLLAPSE_CHARS).trimEnd()}…` : text;

  return (
    <div
      className={cn(
        "flex flex-col rounded-xl border p-3.5",
        tone === "after"
          ? "border-brand-200 bg-brand-50/40"
          : "border-neutral-200 bg-neutral-50/70",
      )}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <span
          className={cn(
            "text-[11px] font-bold tracking-widest uppercase",
            tone === "after" ? "text-brand-700" : "text-neutral-500",
          )}
        >
          {label}
        </span>
      </div>
      <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-neutral-900">
        {shown || t("(No answer)")}
      </p>
      {isLong && (
        <div className="mt-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-xs text-brand-700 hover:bg-brand-100/70"
            onClick={() => setExpanded((v) => !v)}
          >
            {expanded ? t("Show less") : t("Show all")}
          </Button>
        </div>
      )}
    </div>
  );
}

const VOTE_OPTIONS: { value: CompareVote; label: string }[] = [
  { value: "before", label: "Before" },
  { value: "same", label: "Same" },
  { value: "after", label: "After" },
];

export function CompareCard({
  row,
  canVote,
  saving,
  onVote,
}: {
  row: CompareRow;
  canVote: boolean;
  saving: boolean;
  onVote: (idx: number, vote: CompareVote | null) => void;
}) {
  const { t, num } = useI18n();

  return (
    <article>
      <Card className="p-4 sm:p-5">
        <div className="mb-3 flex items-start gap-2.5">
          <Badge tone="neutral" className="mt-0.5 shrink-0">
            {t("Question {n}", { n: num(row.idx + 1) })}
          </Badge>
          <h2 className="text-sm font-semibold leading-snug text-neutral-900 sm:text-[15px]">
            {row.question}
          </h2>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <AnswerPane label={t("Before training")} text={row.before} tone="before" />
          <AnswerPane label={t("After training")} text={row.after} tone="after" />
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-neutral-100 pt-3">
          <span className="text-xs font-semibold text-neutral-600">{t("Which is better?")}</span>
          {canVote ? (
            <div
              role="group"
              aria-label={t("Which is better?")}
              className="inline-flex items-center gap-1.5"
            >
              {VOTE_OPTIONS.map((opt) => {
                const active = row.vote === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={saving}
                    aria-pressed={active}
                    onClick={() => onVote(row.idx, active ? null : opt.value)}
                    className={cn(
                      "h-8 rounded-lg px-3 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-brand-500 disabled:opacity-60",
                      active
                        ? opt.value === "after"
                          ? "bg-emerald-600 text-white shadow-sm"
                          : opt.value === "before"
                            ? "bg-amber-600 text-white shadow-sm"
                            : "bg-neutral-800 text-white shadow-sm"
                        : "border border-neutral-200 bg-white text-neutral-700 hover:bg-neutral-50",
                    )}
                  >
                    {t(opt.label)}
                  </button>
                );
              })}
            </div>
          ) : (
            <span className="text-xs text-neutral-500">
              {row.vote
                ? t("Voted: {choice}", {
                    choice: t(
                      row.vote === "after" ? "After" : row.vote === "before" ? "Before" : "Same",
                    ),
                  })
                : t("Only the person who ran this training can vote.")}
            </span>
          )}
        </div>
      </Card>
    </article>
  );
}
