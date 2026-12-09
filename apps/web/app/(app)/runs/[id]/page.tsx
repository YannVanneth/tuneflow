"use client";

// One run, live: see components/runs/run-view.tsx.

import { useParams } from "next/navigation";
import { RunView } from "@/components/runs/run-view";

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  return <RunView key={id} id={id} />;
}
