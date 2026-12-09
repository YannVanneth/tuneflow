"use client";

// One project, edge to edge: the canvas fills everything right of the sidebar. See components/projects/project-view.tsx.
// ?dataset=<id> (back from making a training file) is handed to the view, which uses it and removes it.

import { useParams, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { ProjectView } from "@/components/projects/project-view";

function Project() {
  const { id } = useParams<{ id: string }>();
  const dataset = useSearchParams().get("dataset");
  return <ProjectView key={id} id={id} datasetId={dataset} />;
}

export default function ProjectPage() {
  return <Suspense><Project /></Suspense>;
}
