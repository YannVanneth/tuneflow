"use client";

import { IconPlayerPlay } from "@tabler/icons-react";
import { Card, EmptyState, PAGE, PageHeader } from "@/components/kit";
import { useI18n } from "@/lib/i18n";

export default function Runs() {
  const { t } = useI18n();
  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Runs")} description={t("Every training your team starts shows up here, with its cost.")} />
      <Card>
        <EmptyState icon={<IconPlayerPlay />} title={t("No trainings yet")}>
          {t("When someone starts training a project, you can follow it here.")}
        </EmptyState>
      </Card>
    </div>
  );
}
