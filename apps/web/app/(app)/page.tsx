"use client";

// Home: a "Start a training" card first; projects arrive in M5, until then a friendly start screen below it.

import { IconArrowRight, IconCoin, IconPlayerPlayFilled, IconUpload, IconBrain } from "@tabler/icons-react";
import { motion } from "motion/react";
import Link from "next/link";
import { Card, EmptyState, PAGE, PageHeader } from "@/components/kit";
import { Romduol, RomduolSprig } from "@/components/romduol";
import { useI18n } from "@/lib/i18n";

const enter = (delay: number) => ({
  initial: { opacity: 0, y: 14, scale: 0.98 }, animate: { opacity: 1, y: 0, scale: 1 }, transition: { duration: 0.35, delay },
});

export default function Home() {
  const { t, num } = useI18n();
  const steps = [
    { icon: <IconUpload />, text: t("Add your examples") },
    { icon: <IconBrain />, text: t("Choose a brain") },
    { icon: <IconCoin />, text: t("See the price, then start") },
  ];
  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Projects")} description={t("Each project teaches an AI model one job, using your own examples.")} />
      <motion.div {...enter(0)}>
        <div className="relative overflow-hidden rounded-2xl border border-brand-700 bg-gradient-to-br from-brand-600 to-brand-950 p-6 text-white shadow-lg shadow-brand-900/30 sm:p-7">
          <div aria-hidden className="pointer-events-none absolute inset-0 opacity-20"
            style={{ backgroundImage: "linear-gradient(rgba(255,255,255,.35) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.35) 1px,transparent 1px)", backgroundSize: "24px 24px" }} />
          <RomduolSprig className="pointer-events-none absolute -top-4 -right-4 size-40 opacity-90 sm:size-48" />
          <div className="relative flex max-w-xl flex-col gap-4">
            <div className="flex flex-col gap-1">
              <span className="text-[11px] font-bold tracking-widest text-brand-200 uppercase">{t("New training")}</span>
              <h2 className="text-2xl font-semibold tracking-tight">{t("Teach your AI something new")}</h2>
              <p className="text-sm text-brand-100">{t("Upload your examples and pick how smart it should be. You see the price in dollars before anything is spent.")}</p>
            </div>
            <ol className="flex flex-wrap gap-2">
              {steps.map((s, i) => (
                <li key={s.text} className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 text-xs font-medium ring-1 ring-white/20 [&_svg]:size-3.5">
                  <span className="grid size-5 place-items-center rounded-full bg-white/20 text-[11px] font-bold">{num(i + 1)}</span>
                  {s.text}
                </li>
              ))}
            </ol>
            <Link href="/runs/new"
              className="group inline-flex h-11 w-fit items-center gap-2 rounded-lg bg-white px-5 text-[15px] font-semibold text-brand-800 shadow-sm transition-colors hover:bg-brand-50">
              <IconPlayerPlayFilled size={18} />{t("Start a training")}
              <IconArrowRight size={18} className="transition-transform group-hover:translate-x-0.5" />
            </Link>
          </div>
        </div>
      </motion.div>
      <motion.div {...enter(0.06)}>
        <Card>
          <EmptyState icon={<Romduol size={30} />} title={t("Your first AI project starts here")}>
            {t("Soon you will pick what the AI should learn, add your examples and press Start. We will tell you the cost before anything is spent.")}
          </EmptyState>
        </Card>
      </motion.div>
    </div>
  );
}
