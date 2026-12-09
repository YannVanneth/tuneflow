"use client";

// "What should your AI learn to do?": the four goals as big pickable cards, in plain words.

import { IconHeadset, IconMessageQuestion, IconPencil, IconTags } from "@tabler/icons-react";
import { ChoiceCard } from "@/components/new-run/parts";
import { useI18n } from "@/lib/i18n";
import { GOALS, type GoalId } from "@/lib/builds-types";

export const GOAL_ICONS: Record<GoalId, React.ReactNode> = {
  answer_questions: <IconMessageQuestion />,
  brand_voice: <IconPencil />,
  support_bot: <IconHeadset />,
  extract_classify: <IconTags />,
};

export function goalLabel(id: GoalId): string {
  return GOALS.find((g) => g.id === id)?.label ?? id;
}

export function GoalCards({ value, onChange }: { value: GoalId | null; onChange: (g: GoalId) => void }) {
  const { t } = useI18n();
  return (
    <div role="radiogroup" aria-label={t("What should your AI learn to do?")} className="grid gap-3 sm:grid-cols-2">
      {GOALS.map((g) => (
        <ChoiceCard key={g.id} selected={value === g.id} onSelect={() => onChange(g.id)}
          icon={GOAL_ICONS[g.id]} title={t(g.label)} hint={t(g.hint)} />
      ))}
    </div>
  );
}
