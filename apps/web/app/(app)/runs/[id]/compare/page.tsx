"use client";

import { useParams } from "next/navigation";
import { CompareView } from "@/components/compare/compare-view";

export default function RunComparePage() {
  const { id } = useParams<{ id: string }>();
  return <CompareView key={id} id={id} />;
}
