"use client";

// Check the examples the AI wrote, then use them to train: see components/review/review-view.tsx.

import { useParams } from "next/navigation";
import { ReviewView } from "@/components/review/review-view";

export default function ReviewPage() {
  const { id } = useParams<{ id: string }>();
  return <ReviewView key={id} id={id} />;
}
