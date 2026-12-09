"use client";

// Home: "Start a new project" first (pick a goal, see the steps and the price), with a smaller way into the
// one-page training form; then a pointer to the projects already made.

import { IconArrowRight, IconCoin, IconFolders, IconPlayerPlayFilled, IconTarget, IconUpload } from "@tabler/icons-react";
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
    { icon: <IconTarget />, text: t("Say what your AI should do") },
    { icon: <IconUpload />, text: t("Add your examples") },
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
              <span className="text-[11px] font-bold tracking-widest text-brand-200 uppercase">{t("New project")}</span>
              <h2 className="text-2xl font-semibold tracking-tight">{t("Teach your AI something new")}</h2>
              <p className="text-sm text-brand-100">{t("Pick a goal and every step is set up for you. You see the price in dollars before anything is spent.")}</p>
            </div>
            <ol className="flex flex-wrap gap-2">
              {steps.map((s, i) => (
                <li key={s.text} className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 text-xs font-medium ring-1 ring-white/20 [&_svg]:size-3.5">
                  <span className="grid size-5 place-items-center rounded-full bg-white/20 text-[11px] font-bold">{num(i + 1)}</span>
                  {s.text}
                </li>
              ))}
            </ol>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <Link href="/projects/new"
                className="group inline-flex h-11 w-fit items-center gap-2 rounded-lg bg-white px-5 text-[15px] font-semibold text-brand-800 shadow-sm transition-colors hover:bg-brand-50">
                <IconPlayerPlayFilled size={18} />{t("Start a new project")}
                <IconArrowRight size={18} className="transition-transform group-hover:translate-x-0.5" />
              </Link>
              <span className="text-[13px] text-brand-100">
                {t("Or use one simple form:")}{" "}
                <Link href="/runs/new" className="font-semibold text-white underline-offset-2 hover:underline">{t("Start a training")}</Link>
              </span>
            </div>
          </div>
        </div>
      </motion.div>
      <motion.div {...enter(0.06)}>
        <Card>
          <EmptyState icon={<Romduol size={30} />} title={t("Your AI projects live here")}
            actions={<Link href="/projects" className="inline-flex h-9 items-center gap-2 rounded-lg border border-neutral-200 bg-white px-3.5 text-sm font-semibold hover:bg-neutral-50"><IconFolders size={16} />{t("See all of them")}</Link>}>
            {t("Each project keeps its steps, its price and every training it has had.")}
          </EmptyState>
        </Card>
      </motion.div>
    </div>
  );
}
