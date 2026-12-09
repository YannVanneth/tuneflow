"use client";

// One set of examples: files, price, progress. See components/builds/build-view.tsx.

import { useParams } from "next/navigation";
import { BuildView } from "@/components/builds/build-view";

export default function BuildPage() {
  const { id } = useParams<{ id: string }>();
  return <BuildView key={id} id={id} />;
}
