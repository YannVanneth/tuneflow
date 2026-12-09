"use client";

// The registry names icons as strings (e.g. "IconHeadset"); this turns the ones we use into components.

import {
  IconFilter, IconHeadset, IconMessageQuestion, IconSparkles, IconSpeakerphone,
} from "@tabler/icons-react";
import type { TemplateId } from "@/lib/workflow-types";

const ICONS: Record<string, React.ComponentType<{ size?: number; className?: string }>> = {
  IconMessageQuestion, IconSpeakerphone, IconHeadset, IconFilter, IconSparkles,
};

const TEMPLATE_ICON: Record<TemplateId, string> = {
  answer_questions: "IconMessageQuestion",
  brand_voice: "IconSpeakerphone",
  support_bot: "IconHeadset",
  extract_classify: "IconFilter",
  custom: "IconSparkles",
};

/** An icon by its registry name; unknown names get the sparkles. */
export function GoalIcon({ name, template, size = 22, className }: {
  name?: string; template?: TemplateId; size?: number; className?: string;
}) {
  const Icon = ICONS[name ?? (template ? TEMPLATE_ICON[template] : "")] ?? IconSparkles;
  return <Icon size={size} className={className} aria-hidden />;
}
