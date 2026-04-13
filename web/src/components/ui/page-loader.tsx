"use client";

import { cx } from "./cx";
import { Surface } from "./surface";

export function PageLoader({
  title = "Loading dashboard data",
  description = "Preparing the latest dashboard state for this view.",
  className,
}: {
  title?: string;
  description?: string;
  className?: string;
}) {
  return (
    <Surface
      className={cx(
        "space-y-5 border-dashed border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] py-10",
        className,
      )}
    >
      <div className="mx-auto max-w-2xl text-center" role="status" aria-live="polite">
        <div className="mx-auto mb-4 h-10 w-10 animate-pulse rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)]" />
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
        <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
      </div>

      <div className="grid gap-3 md:grid-cols-3" aria-hidden="true">
        <div className="h-20 animate-pulse rounded-[1rem] bg-[var(--surface-panel)]" />
        <div className="h-20 animate-pulse rounded-[1rem] bg-[var(--surface-panel)] [animation-delay:120ms]" />
        <div className="h-20 animate-pulse rounded-[1rem] bg-[var(--surface-panel)] [animation-delay:240ms]" />
      </div>
    </Surface>
  );
}
