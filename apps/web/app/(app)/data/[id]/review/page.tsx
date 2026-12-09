"use client";

// Check the examples the AI wrote, then use them to train: see components/review/review-view.tsx. With
// ?project=<id> the examples go back to that project; without one they can start a new project.

import { useParams, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { ReviewView } from "@/components/review/review-view";

export default function ReviewPage() {
  return <Suspense fallback={null}><Review /></Suspense>;
}

function Review() {
  const { id } = useParams<{ id: string }>();
  const project = useSearchParams().get("project");
  return <ReviewView key={id} id={id} project={project} />;
}
