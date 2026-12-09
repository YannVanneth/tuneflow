"use client";

// Start a new training, with the price shown before anything is spent.

import { Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { IconArrowLeft, IconArrowRight, IconFileText } from "@tabler/icons-react";
import { PAGE, PageHeader } from "@/components/kit";
import { NewRunForm } from "@/components/new-run/new-run-form";
import { useI18n } from "@/lib/i18n";

export default function NewRun() {
  const { t } = useI18n();
  return (
    <div className={PAGE.form}>
      <PageHeader title={t("Start a new training")}
        description={t("Five short steps. You see the price in dollars before anything is spent.")}
        actions={
          <Link href="/runs" className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900">
            <IconArrowLeft size={15} />{t("All trainings")}
          </Link>
        } />
      <Link href="/data/new"
        className="group -mt-1 flex items-center gap-2.5 self-start rounded-xl border border-dashed border-brand-300 bg-white/70 px-3.5 py-2 text-[13px] text-neutral-600 transition-colors hover:border-brand-500 hover:bg-brand-50">
        <IconFileText size={16} className="shrink-0 text-brand-600" />
        <span>{t("No training file?")} <span className="font-semibold text-brand-700">{t("Make one from your documents")}</span></span>
        <IconArrowRight size={14} className="text-brand-600 transition-transform group-hover:translate-x-0.5" />
      </Link>
      <Suspense fallback={null}>
        <FormFromLink />
      </Suspense>
    </div>
  );
}

/** /runs/new?dataset=<id>: start with that training file chosen (the review screen's "Use to train" links here). */
function FormFromLink() {
  const dataset = useSearchParams().get("dataset");
  return <NewRunForm datasetId={dataset} />;
}
