import type { ReactNode } from "react";
import { cx } from "./cx";

type EmptyStateTone = "neutral" | "danger" | "info";

const TONE_STYLES: Record<EmptyStateTone, string> = {
  neutral: "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)]",
  danger: "border-rose-200 bg-rose-50/80",
  info: "border-sky-200 bg-sky-50/80",
};

export function EmptyState({
  title,
  description,
  actions,
  icon,
  tone = "neutral",
  className,
}: {
  title: string;
  description: string;
  actions?: ReactNode;
  icon?: ReactNode;
  tone?: EmptyStateTone;
  className?: string;
}) {
  return (
    <div
      className={cx(
        "rounded-[1.5rem] border border-dashed px-6 py-12 text-center",
        TONE_STYLES[tone],
        className,
      )}
    >
      {icon ? <div className="mb-4 flex justify-center text-3xl">{icon}</div> : null}
      <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
      <p className="mx-auto mt-3 max-w-2xl text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
      {actions ? <div className="mt-6 flex flex-wrap items-center justify-center gap-3">{actions}</div> : null}
    </div>
  );
}
