import { cx } from "./cx";

type StatusTone = "success" | "warning" | "danger" | "neutral" | "info";

const TONE_STYLES: Record<StatusTone, { badge: string; dot: string }> = {
  success: {
    badge: "border-emerald-200 bg-emerald-50 text-emerald-800",
    dot: "bg-emerald-500",
  },
  warning: {
    badge: "border-amber-200 bg-amber-50 text-amber-800",
    dot: "bg-amber-500",
  },
  danger: {
    badge: "border-rose-200 bg-rose-50 text-rose-800",
    dot: "bg-rose-500",
  },
  neutral: {
    badge: "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] text-[var(--text-secondary)]",
    dot: "bg-[var(--text-tertiary)]",
  },
  info: {
    badge: "border-sky-200 bg-sky-50 text-sky-800",
    dot: "bg-sky-500",
  },
};

export function StatusBadge({
  label,
  tone,
  showDot = true,
  className,
}: {
  label: string;
  tone: StatusTone;
  showDot?: boolean;
  className?: string;
}) {
  const styles = TONE_STYLES[tone];

  return (
    <span
      data-tone={tone}
      className={cx(
        "inline-flex items-center gap-2 rounded-full border px-2.5 py-1 text-xs font-medium",
        styles.badge,
        className,
      )}
    >
      {showDot ? <span aria-hidden="true" className={cx("h-1.5 w-1.5 rounded-full", styles.dot)} /> : null}
      <span>{label}</span>
    </span>
  );
}
