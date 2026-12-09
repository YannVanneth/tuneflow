"use client";

// Start a new training, with the price shown before anything is spent.

import Link from "next/link";
import { IconArrowLeft } from "@tabler/icons-react";
import { PAGE, PageHeader } from "@/components/kit";
import { NewRunForm } from "@/components/new-run/new-run-form";
import { useI18n } from "@/lib/i18n";

export default function NewRun() {
  const { t } = useI18n();
  return (
    <div className={PAGE.form}>
      <PageHeader title={t("Start a new training")}
        description={t("Four short steps. You see the price in dollars before anything is spent.")}
        actions={
          <Link href="/runs" className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900">
            <IconArrowLeft size={15} />{t("All trainings")}
          </Link>
        } />
      <NewRunForm />
    </div>
  );
}
