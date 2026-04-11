import type { InputHTMLAttributes } from "react";
import { cx } from "./cx";

export function SearchField({
  label,
  className,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">{label}</span>
      <input
        type="search"
        className={cx(
          "w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] focus:border-[var(--border-strong)]",
          className,
        )}
        {...props}
      />
    </label>
  );
}
