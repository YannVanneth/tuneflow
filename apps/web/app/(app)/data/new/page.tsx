"use client";

// Make training examples from your own files: pick a goal and a name first. From a project
// (/data/new?project=<id>) the project's goal is used and the person comes back to the project afterwards.

import { IconArrowLeft } from "@tabler/icons-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { NewBuildForm } from "@/components/builds/new-build-form";
import { PAGE, PageHeader } from "@/components/kit";
import { useI18n } from "@/lib/i18n";

export default function NewBuild() {
  return (
    <Suspense fallback={null}>
      <NewBuildPage />
    </Suspense>
  );
}

function NewBuildPage() {
  const { t } = useI18n();
  const project = useSearchParams().get("project");
  return (
    <div className={PAGE.form}>
      <PageHeader title={t("Make training examples from your files")}
        description={t("Pick what your AI should learn, add your documents, and see the price before anything is spent.")}
        actions={
          <Link href={project ? `/projects/${encodeURIComponent(project)}` : "/data"}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900">
            <IconArrowLeft size={15} />{project ? t("Back to the project") : t("All your data")}
          </Link>
        } />
      <NewBuildForm project={project} />
    </div>
  );
}
