import type { InputHTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

type CheckboxCardProps = Omit<InputHTMLAttributes<HTMLInputElement>, "className" | "type"> & {
  children: ReactNode;
  className?: string;
};

export function CheckboxCard({
  children,
  className,
  disabled,
  ...props
}: CheckboxCardProps) {
  return (
    <label
      className={cx(
        "relative flex min-h-11 cursor-pointer items-start gap-3 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 transition hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]",
        disabled ? "cursor-not-allowed opacity-60" : undefined,
        className,
      )}
    >
      <input
        type="checkbox"
        disabled={disabled}
        className="peer absolute inset-0 z-10 h-full w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
        {...props}
      />
      <span
        aria-hidden="true"
        className="mt-1 grid h-5 w-5 shrink-0 place-items-center rounded-[0.35rem] border border-[var(--border-strong)] bg-[var(--surface-panel)] text-[0.7rem] font-bold text-transparent transition peer-focus-visible:ring-2 peer-focus-visible:ring-[var(--border-strong)] peer-checked:border-[var(--text-primary)] peer-checked:bg-[var(--text-primary)] peer-checked:text-white"
      >
        ✓
      </span>
      <span className="min-w-0">{children}</span>
    </label>
  );
}
