"use client";

import { IconArrowLeft, IconColumns2 } from "@tabler/icons-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Button, Card, EmptyState, PAGE, PageHeader, Spinner, useToast } from "@/components/kit";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { CompareCard } from "./compare-card";
import { CompareSummaryBar } from "./summary-bar";
import type { CompareResponse, CompareVote, VoteResponse } from "./types";

export function CompareView({ id }: { id: string }) {
  const { t } = useI18n();
  const { toast } = useToast();
  const [data, setData] = useState<CompareResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingIdx, setSavingIdx] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api<CompareResponse>(`/api/runs/${encodeURIComponent(id)}/compare`);
      setData(res);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : t("Could not load the comparison answers. Please try again."),
      );
    } finally {
      setLoading(false);
    }
  }, [id, t]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleVote = useCallback(
    async (idx: number, vote: CompareVote | null) => {
      if (!data) return;
      setSavingIdx(idx);
      try {
        const res = await api<VoteResponse>(
          `/api/runs/${encodeURIComponent(id)}/compare/${idx}/vote`,
          { method: "PUT", body: JSON.stringify({ vote }) },
        );
        setData((prev) =>
          prev
            ? {
                ...prev,
                rows: prev.rows.map((r) => (r.idx === res.idx ? { ...r, vote: res.vote } : r)),
                summary: res.summary,
              }
            : prev,
        );
      } catch (err) {
        toast(err instanceof ApiError ? err.message : t("Saving did not work. Please try again."), "err");
      } finally {
        setSavingIdx(null);
      }
    },
    [data, id, t, toast],
  );

  const backLink = (
    <Link
      href={`/runs/${encodeURIComponent(id)}`}
      className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-neutral-200 bg-white px-3.5 text-sm font-semibold text-neutral-700 hover:bg-neutral-50"
    >
      <IconArrowLeft className="size-4" />
      {t("Back to training")}
    </Link>
  );

  return (
    <div className={PAGE.list}>
      <PageHeader
        title={t("Compare answers")}
        description={
          data?.run_name
            ? t("See how {name} answered before and after training.", { name: data.run_name })
            : t("See how your AI answered before and after training.")
        }
        actions={backLink}
      />

      {loading ? (
        <Card className="flex items-center justify-center gap-2.5 p-10 text-sm text-neutral-500">
          <Spinner />
          <span>{t("Loading answers…")}</span>
        </Card>
      ) : error ? (
        <Card className="flex flex-col items-start gap-3 p-6">
          <p className="text-sm text-red-700">{t(error)}</p>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()}>
            {t("Try again")}
          </Button>
        </Card>
      ) : !data || data.rows.length === 0 ? (
        <EmptyState
          icon={<IconColumns2 className="size-6" />}
          title={t("No comparison answers yet")}
          actions={backLink}
        >
          {t(
            "This training did not save before-and-after test answers. Next time, include test questions in your training set to compare answers side by side.",
          )}
        </EmptyState>
      ) : (
        <div className="flex flex-col gap-4">
          <CompareSummaryBar summary={data.summary} />
          <div className="flex flex-col gap-4">
            {data.rows.map((row) => (
              <CompareCard
                key={row.idx}
                row={row}
                canVote={data.can_vote}
                saving={savingIdx === row.idx}
                onVote={handleVote}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
