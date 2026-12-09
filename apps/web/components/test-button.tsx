"use client";

// The "Test" button next to a connection: a spinner while it checks, then the API's plain message in green or red.

import { IconAlertCircle, IconCircleCheck, IconPlugConnected } from "@tabler/icons-react";
import { useState } from "react";
import { Button } from "@/components/kit";
import { ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { TestResult } from "@/lib/types";

export function TestButton({ onTest, disabled }: { onTest: () => Promise<TestResult>; disabled?: boolean }) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<TestResult | null>(null);

  const run = async () => {
    setBusy(true);
    setResult(null);
    try {
      setResult(await onTest());
    } catch (e) {
      setResult({ ok: false, message: e instanceof ApiError ? e.message : t("The test could not run. Please try again.") });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-w-0 flex-wrap items-center gap-3">
      <Button onClick={run} loading={busy} disabled={disabled}>
        <IconPlugConnected />
        {t("Test")}
      </Button>
      {result && (
        <p role="status" className={cn("flex min-w-0 items-start gap-1.5 text-[13px] font-medium",
          result.ok ? "text-emerald-700" : "text-red-600")}>
          {result.ok ? <IconCircleCheck size={16} className="mt-0.5 shrink-0" /> : <IconAlertCircle size={16} className="mt-0.5 shrink-0" />}
          <span>{result.message}</span>
        </p>
      )}
    </div>
  );
}
