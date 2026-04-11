import { cx } from "./cx";

type MetricTone = "default" | "accent" | "success" | "warning";

const TONE_STYLES: Record<MetricTone, string> = {
  default: "bg-[var(--surface-panel)]",
  accent: "bg-[var(--accent-soft)]",
  success: "bg-emerald-50",
  warning: "bg-amber-50",
};

export function MetricCard({
  label,
  value,
  helper,
  mono = false,
  tone = "default",
  className,
}: {
  label: string;
  value: string;
  helper?: string;
  mono?: boolean;
  tone?: MetricTone;
  className?: string;
}) {
  return (
    <div
      className={cx(
        "rounded-[1.35rem] border border-[var(--border-subtle)] p-5 shadow-[var(--dashboard-shadow-soft)]",
        TONE_STYLES[tone],
        className,
      )}
    >
      <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
        {label}
      </div>
      <div className={cx("mt-3 text-3xl font-semibold tracking-[-0.03em] text-[var(--text-primary)]", mono && "font-mono text-2xl")}>{value}</div>
      {helper ? <div className="mt-2 text-sm text-[var(--text-secondary)]">{helper}</div> : null}
    </div>
  );
}
