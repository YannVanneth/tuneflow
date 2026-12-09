"use client";

import { PAGE, PageHeader } from "@/components/kit";
import { NotificationsForm } from "@/components/notify/notifications-form";
import { useI18n } from "@/lib/i18n";

export default function NotificationsPage() {
  const { t } = useI18n();
  return (
    <div className={PAGE.form}>
      <PageHeader
        title={t("Notifications")}
        description={t("Choose how to hear when a training finishes or fails.")}
      />
      <NotificationsForm />
    </div>
  );
}
