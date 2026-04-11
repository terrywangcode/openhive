import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md";

const VARIANT_STYLES: Record<ButtonVariant, string> = {
  primary:
    "border-[var(--text-primary)] bg-[var(--text-primary)] text-white hover:border-black hover:bg-black disabled:border-[color:color-mix(in_srgb,var(--text-primary)_40%,white_60%)] disabled:bg-[color:color-mix(in_srgb,var(--text-primary)_40%,white_60%)]",
  secondary:
    "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-primary)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]",
  ghost:
    "border-transparent bg-transparent text-[var(--text-secondary)] hover:border-[var(--border-subtle)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
  danger:
    "border-[var(--danger-primary)] bg-[var(--danger-primary)] text-white hover:bg-[color:color-mix(in_srgb,var(--danger-primary)_92%,black_8%)] hover:border-[color:color-mix(in_srgb,var(--danger-primary)_92%,black_8%)]",
};

const SIZE_STYLES: Record<ButtonSize, string> = {
  sm: "min-h-9 px-3 py-2 text-sm",
  md: "min-h-10 px-4 py-2.5 text-sm",
};

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  leadingIcon?: ReactNode;
  trailingIcon?: ReactNode;
};

export function Button({
  className,
  children,
  variant = "primary",
  size = "md",
  leadingIcon,
  trailingIcon,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-2xl border font-medium shadow-[var(--dashboard-shadow-soft)] transition focus-visible:outline-none focus-visible:ring-0 disabled:cursor-not-allowed disabled:opacity-60",
        VARIANT_STYLES[variant],
        SIZE_STYLES[size],
        className,
      )}
      {...props}
    >
      {leadingIcon}
      <span>{children}</span>
      {trailingIcon}
    </button>
  );
}
