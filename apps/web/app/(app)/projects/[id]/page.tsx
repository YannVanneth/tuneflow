"use client";

// One project: the canvas, the price and Start. See components/projects/project-view.tsx.

import { useParams } from "next/navigation";
import { PAGE } from "@/components/kit";
import { ProjectView } from "@/components/projects/project-view";

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <div className={PAGE.grid}>
      <ProjectView key={id} id={id} />
    </div>
  );
}
