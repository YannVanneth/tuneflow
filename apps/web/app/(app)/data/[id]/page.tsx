"use client";

// One set of examples: files, price, progress. See components/builds/build-view.tsx. ?project=<id> is kept so the
// person comes back to that project once the examples are checked.

import { useParams, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { BuildView } from "@/components/builds/build-view";

export default function BuildPage() {
  return <Suspense fallback={null}><Build /></Suspense>;
}

function Build() {
  const { id } = useParams<{ id: string }>();
  const project = useSearchParams().get("project");
  return <BuildView key={id} id={id} project={project} />;
}
