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
    <Surface tone="tint" className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
        <p className="mt-1 max-w-3xl text-sm text-[var(--text-secondary)]">
          {description}
        </p>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        {items.map((item) => (
          <Surface key={item.id} tone="muted" padding="compact" className="flex h-full flex-col justify-between space-y-4 shadow-none">
            <div>
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">{item.title}</h3>
              <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                {item.description}
              </p>
            </div>

            <div>
              <ActionLink href={`#${item.id}`} variant="subtle">
                {t("sectionDirectory.jump")}
              </ActionLink>
            </div>
          </Surface>
        ))}
      </div>
    </Surface>
  );
}
