import type { InputHTMLAttributes } from "react";
import { cx } from "./cx";

export function TextField({
  label,
  helperText,
  className,
  inputClassName,
  mono = false,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  helperText?: string;
  inputClassName?: string;
  mono?: boolean;
}) {
  return (
    <label className={cx("block", className)}>
      <span className="mb-1.5 block text-sm font-medium text-[var(--text-secondary)]">{label}</span>
      <input
        className={cx(
          "w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2.5 text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none",
          mono ? "font-mono text-xs" : undefined,
          inputClassName,
        )}
        {...props}
      />
      {helperText ? <span className="mt-1.5 block text-xs text-[var(--text-tertiary)]">{helperText}</span> : null}
    </label>
  );
}
