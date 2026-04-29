import { cx } from "./cx";

export type TabOption<T extends string | number> = {
  value: T;
  label: string;
};

export function Tabs<T extends string | number>({
  value,
  options,
  onChange,
  ariaLabel,
}: {
  value: T;
  options: readonly TabOption<T>[];
  onChange: (value: T) => void;
  ariaLabel: string;
}) {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className="inline-flex items-center gap-1 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-1 shadow-[var(--dashboard-shadow-soft)]"
    >
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(option.value)}
            className={cx(
              "h-11 cursor-pointer whitespace-nowrap rounded-full px-[13px] text-[0.84rem] leading-[1.2] font-medium transition md:h-8 md:px-[11px]",
              selected
                ? "bg-[var(--text-primary)] text-white shadow-[var(--dashboard-shadow-soft)]"
                : "text-[var(--text-secondary)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
