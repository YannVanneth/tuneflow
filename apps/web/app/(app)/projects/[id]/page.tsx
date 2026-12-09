"use client";

// One project: the canvas, the price and Start. See components/projects/project-view.tsx.

import { useParams } from "next/navigation";
import { PAGE } from "@/components/kit";
import { cn } from "@/lib/cn";
import { ProjectView } from "@/components/projects/project-view";

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <div className={cn(PAGE.grid, "max-w-none")}>
      <ProjectView key={id} id={id} />
    </div>
  );
}
