"use client";

// Home: projects arrive in M5; until then, a friendly start screen.

import { motion } from "motion/react";
import { Card, EmptyState, PAGE, PageHeader } from "@/components/kit";
import { Romduol } from "@/components/romduol";
import { useI18n } from "@/lib/i18n";

export default function Home() {
  const { t } = useI18n();
  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Projects")} description={t("Each project teaches an AI model one job, using your own examples.")} />
      <motion.div initial={{ opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: 0.35 }}>
        <Card>
          <EmptyState icon={<Romduol size={30} />} title={t("Your first AI project starts here")}>
            {t("Soon you will pick what the AI should learn, add your examples and press Start. We will tell you the cost before anything is spent.")}
          </EmptyState>
        </Card>
      </motion.div>
    </div>
  );
}
