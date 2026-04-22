"use client";

import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { buildDashboardNavSections } from "@/components/navbar";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";

export function DashboardConsoleMap({
  currentPath,
  isAdmin = false,
}: {
  currentPath: string;
  isAdmin?: boolean;
}) {
  const { language, t } = useDashboardLanguage();
  const sections = buildDashboardNavSections(language, { isAdmin });

  return (
    <Surface tone="tint" className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("consoleMap.title")}</h2>
        <p className="mt-1 max-w-3xl text-sm text-[var(--text-secondary)]">
          {t("consoleMap.description")}
        </p>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        {sections.map((section) => (
          <Surface key={section.id} tone="muted" padding="compact" className="space-y-4 shadow-none">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {section.label}
            </p>

            <div className="grid gap-3 sm:grid-cols-2">
              {section.items.map((item) => {
                const isCurrent = item.match(currentPath);
                const Icon = item.icon;

                return (
                  <div
                    key={item.href}
                    className="flex h-full min-h-[10.5rem] flex-col justify-between rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
                  >
                    <div className="space-y-3">
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex h-9 w-9 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--text-primary)]">
                          <Icon className="h-4 w-4" />
                        </div>
                        {isCurrent ? <Chip tone="accent">{t("consoleMap.current")}</Chip> : null}
                      </div>

                      <div>
                        <h3 className="text-sm font-semibold text-[var(--text-primary)]">{item.label}</h3>
                        <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">
                          {item.description}
                        </p>
                      </div>
                    </div>

                    <div className="pt-4">
                      {isCurrent ? null : (
                        <ActionLink href={item.href} variant="subtle">
                          {t("consoleMap.open")}
                        </ActionLink>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </Surface>
        ))}
      </div>
    </Surface>
  );
}
