import type { ReactNode } from "react";
import { cx } from "./cx";

type ChipTone = "neutral" | "accent" | "success" | "warning" | "danger" | "info";

const TONE_STYLES: Record<ChipTone, string> = {
  neutral: "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] text-[var(--text-secondary)]",
  accent: "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--text-primary)]",
  success: "border-emerald-200 bg-emerald-50 text-emerald-800",
  warning: "border-amber-200 bg-amber-50 text-amber-800",
  danger: "border-rose-200 bg-rose-50 text-rose-800",
  info: "border-sky-200 bg-sky-50 text-sky-800",
};

export function Chip({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: ChipTone;
  className?: string;
}) {
  return (
    <span
      className={cx(
        "inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium",
        TONE_STYLES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}
