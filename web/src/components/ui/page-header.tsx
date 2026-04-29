import type { ReactNode } from "react";
import { cx } from "./cx";

export function PageHeader({
  kicker,
  title,
  subtitle,
  actions,
  actionsClassName,
  className,
  shellContextVisible = false,
}: {
  kicker?: string;
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  actionsClassName?: string;
  className?: string;
  shellContextVisible?: boolean;
}) {
  return (
    <header className={cx("flex flex-col gap-3 md:flex-row md:items-end md:justify-between", className)}>
      <div className="min-w-0">
        {kicker && !shellContextVisible ? (
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {kicker}
          </p>
        ) : null}
        <h1 className={cx(
          "text-[1.18rem] font-semibold tracking-[-0.03em] text-[var(--text-primary)]",
          shellContextVisible ? "sr-only" : undefined,
          kicker && !shellContextVisible ? "mt-1.5" : undefined,
        )}>
          {title}
        </h1>
        {subtitle ? (
          <p className="mt-1 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">{subtitle}</p>
        ) : null}
      </div>
      {actions ? (
        <div className={cx("flex shrink-0 flex-wrap items-center gap-2", actionsClassName)}>
          {actions}
        </div>
      ) : null}
    </header>
  );
}
