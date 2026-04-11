import type { SelectHTMLAttributes } from "react";
import { cx } from "./cx";

export type SelectOption = {
  value: string;
  label: string;
};

export function SelectField({
  label,
  options,
  helperText,
  className,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & {
  label: string;
  options: SelectOption[];
  helperText?: string;
}) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">{label}</span>
      <select
        className={cx(
          "w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)]",
          className,
        )}
        {...props}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      {helperText ? <span className="mt-1.5 block text-xs text-[var(--text-tertiary)]">{helperText}</span> : null}
    </label>
  );
}
