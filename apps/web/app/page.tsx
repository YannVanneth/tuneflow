"use client";

// Placeholder home until the login, setup wizard and app shell arrive (M1 Tasks 6 and 7).

import { motion } from "motion/react";
import { Logo } from "@/components/logo";
import { Romduol } from "@/components/romduol";
import { Button } from "@/components/kit";
import { LANGUAGES, useI18n } from "@/lib/i18n";

export default function Home() {
  const { lang, setLang, t } = useI18n();
  return (
    <main className="relative grid min-h-full place-items-center px-4 py-10">
      <div className="absolute top-4 right-4 flex gap-1">
        {LANGUAGES.map(([code, name]) => (
          <Button key={code} size="sm" variant={lang === code ? "secondary" : "ghost"} onClick={() => setLang(code)}
            className={code === "km" ? "font-khmer" : undefined}>
            {name}
          </Button>
        ))}
      </div>
      <motion.div
        initial={{ opacity: 0, y: 14, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.4 }}
        className="flex max-w-lg flex-col items-center gap-5 text-center"
      >
        <Romduol size={88} />
        <div className="flex flex-col gap-1.5">
          <p lang="km" className="font-khmer text-sm text-brand-600">AI របស់អ្នក បង្វឹកតាមរបៀបរបស់អ្នក</p>
          <h1 className="text-xl font-semibold tracking-tight">{t("Your AI, trained your way")}</h1>
          <p className="text-sm text-neutral-500">
            {t("Teach an AI model with your own examples — no code, no setup headaches.")}
          </p>
        </div>
        <Logo />
      </motion.div>
    </main>
  );
}
