"use client";

import { useParams } from "next/navigation";
import { PlaygroundView } from "@/components/playground/chat-view";

export default function RunChatPage() {
  const { id } = useParams<{ id: string }>();
  return <PlaygroundView key={id} id={id} />;
}
