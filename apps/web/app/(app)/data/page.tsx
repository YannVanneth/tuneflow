"use client";

// Your data: the sets of training examples made from people's own files, newest first.

import { IconPlus } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import { BuildCard } from "@/components/builds/build-card";
import { isBusy } from "@/components/builds/format";
import { Card, EmptyState, PAGE, PageHeader, Spinner } from "@/components/kit";
import { Romduol } from "@/components/romduol";
import { LinkButton } from "@/components/runs/bits";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { BuildOut } from "@/lib/builds-types";

const REFRESH_MS = 5000;

export default function DataList() {
  const { t } = useI18n();
  const still = useReducedMotion();
  const [builds, setBuilds] = useState<BuildOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = async () => {
      try {
        const list = await api<BuildOut[]>("/api/builds");
        if (!alive) return;
        setBuilds(list);
        setError(null);
        if (list.some(isBusy)) timer = setTimeout(load, REFRESH_MS);
      } catch (e) {
        if (!alive) return;
        setError(e instanceof ApiError ? e.message : "Your data could not be loaded. Please try again.");
        timer = setTimeout(load, REFRESH_MS * 2);
      }
    };
    void load();
    return () => { alive = false; clearTimeout(timer); };
  }, []);

  const make = <LinkButton href="/data/new"><IconPlus />{t("Make examples from files")}</LinkButton>;

  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Your data")} description={t("Training examples made from your own documents. Check them, then use them to train.")}
        actions={builds && builds.length > 0 ? make : undefined} />
      {error && !builds ? (
        <p role="alert" className="text-sm text-red-600">{t(error)}</p>
      ) : !builds ? (
        <div className="grid place-items-center py-16 text-brand-600"><Spinner /></div>
      ) : builds.length === 0 ? (
        <Card>
          <EmptyState icon={<Romduol size={34} />} title={t("Turn your documents into training examples")} actions={make}>
            {t("Drop in handbooks, FAQs or spreadsheets. An AI writes practice examples from them, and you see the price before anything is spent.")}
          </EmptyState>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {builds.map((b, i) => (
            <motion.div key={b.id} className="min-w-0" initial={still ? false : { opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ delay: Math.min(i, 8) * 0.06, duration: 0.3 }}>
              <BuildCard build={b} />
            </motion.div>
          ))}
        </div>
      )}
    </div>
  );
}
