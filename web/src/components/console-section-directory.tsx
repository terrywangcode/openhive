"use client";

import { ActionLink } from "@/components/ui/action-link";
import { Surface } from "@/components/ui/surface";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";

type ConsoleSectionDirectoryItem = {
  id: string;
  title: string;
  description: string;
};

export function ConsoleSectionDirectory({
  title,
  description,
  items,
}: {
  title: string;
  description: string;
  items: ConsoleSectionDirectoryItem[];
}) {
  const { t } = useDashboardLanguage();

  return (
    <Surface tone="tint" padding="compact" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-base font-semibold text-[var(--text-primary)]">{title}</h2>
          <p className="mt-1 max-w-3xl text-sm text-[var(--text-secondary)]">
            {description}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {items.map((item) => (
          <ActionLink
            key={item.id}
            href={`#${item.id}`}
            variant="subtle"
            title={item.description}
            aria-label={`${t("sectionDirectory.jump")}: ${item.title}`}
          >
            <h3 className="text-[0.84rem] font-medium">{item.title}</h3>
          </ActionLink>
        ))}
      </div>
    </Surface>
  );
}
