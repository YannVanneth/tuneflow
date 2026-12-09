"use client";

import { IconArrowRight } from "@tabler/icons-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Button, KmSub } from "@/components/kit";
import { RomduolSprig } from "@/components/romduol";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

/** The finish line: marks setup as done, then sends the admin into the app. */
export function DoneStep({ onFinish }: { onFinish: () => void }) {
  const { t } = useI18n();
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api("/api/setup/complete", { method: "POST" })
      .then(() => setReady(true))
      .catch((e) => setError(e instanceof ApiError ? e.message : t("Something went wrong. Please try again.")));
  }, [t]);

  return (
    <motion.div initial={{ opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: 0.4 }}
      className="flex flex-col items-center gap-5 py-6 text-center">
      <RomduolSprig className="h-28 w-auto" />
      <div className="flex flex-col gap-1.5">
        <KmSub as="p" className="text-sm text-brand-600">រួចរាល់ហើយ!</KmSub>
        <h1 className="text-xl font-semibold tracking-tight">{t("Your team space is ready")}</h1>
        <p className="max-w-md text-sm text-neutral-500">
          {t("You can change any of these settings later in Admin → Settings, and invite your team from Admin → Team.")}
        </p>
      </div>
      {error && <p role="alert" className="text-[13px] font-medium text-red-600">{error}</p>}
      <Button variant="primary" size="lg" disabled={!ready} onClick={onFinish}>{t("Go to my workspace")}<IconArrowRight /></Button>
    </motion.div>
  );
}
