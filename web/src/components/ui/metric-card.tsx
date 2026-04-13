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
        "rounded-[1rem] border border-[var(--border-subtle)] p-3.5 shadow-[var(--dashboard-shadow-soft)]",
        TONE_STYLES[tone],
        className,
      )}
    >
      <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
        {label}
      </div>
      <div className={cx("mt-2 text-[1.35rem] font-semibold tracking-[-0.03em] text-[var(--text-primary)]", mono && "font-mono text-[1.12rem]")}>{value}</div>
      {helper ? <div className="mt-1.5 text-[12px] leading-4 text-[var(--text-secondary)]">{helper}</div> : null}
    </div>
  );
}
