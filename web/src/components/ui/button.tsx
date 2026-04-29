import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

type ButtonVariant =
  | "primary"
  | "secondary"
  | "ghost"
  | "plain"
  | "plainPrimary"
  | "plainDanger"
  | "danger"
  | "success"
  | "warning";
type ButtonSize = "sm" | "md";

const VARIANT_STYLES: Record<ButtonVariant, string> = {
  primary:
    "border-[var(--text-primary)] bg-[var(--text-primary)] text-white hover:border-black hover:bg-black disabled:border-[color:color-mix(in_srgb,var(--text-primary)_40%,white_60%)] disabled:bg-[color:color-mix(in_srgb,var(--text-primary)_40%,white_60%)]",
  secondary:
    "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-primary)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)]",
  ghost:
    "border-transparent bg-transparent text-[var(--text-secondary)] hover:border-[var(--border-subtle)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
  plain:
    "border-transparent bg-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]",
  plainPrimary:
    "border-transparent bg-transparent text-[var(--text-primary)] hover:text-[var(--text-primary)]",
  plainDanger:
    "border-transparent bg-transparent text-[var(--danger-primary)] hover:text-[var(--danger-primary)]",
  danger:
    "border-[var(--danger-primary)] bg-[var(--danger-primary)] text-white hover:bg-[color:color-mix(in_srgb,var(--danger-primary)_92%,black_8%)] hover:border-[color:color-mix(in_srgb,var(--danger-primary)_92%,black_8%)]",
  success:
    "border-emerald-700 bg-emerald-700 text-white hover:border-emerald-800 hover:bg-emerald-800 disabled:border-emerald-200 disabled:bg-emerald-100 disabled:text-emerald-800 disabled:opacity-100",
  warning:
    "border-amber-300 bg-amber-50 text-amber-900 hover:border-amber-300 hover:bg-amber-100 hover:text-amber-900 disabled:border-amber-200 disabled:bg-amber-100 disabled:text-amber-900 disabled:opacity-100",
};

const SIZE_STYLES: Record<ButtonSize, string> = {
  sm: "h-11 px-[13px] text-[0.84rem] leading-[1.2] md:h-8 md:px-[11px]",
  md: "h-11 px-4 text-[0.84rem] leading-[1.2] md:h-9 md:px-3.5",
};

const ICON_STYLES: Record<ButtonSize, string> = {
  sm: "[&_svg]:h-[14px] [&_svg]:w-[14px] [&_svg]:shrink-0",
  md: "[&_svg]:h-[14px] [&_svg]:w-[14px] [&_svg]:shrink-0",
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
  size = "sm",
  leadingIcon,
  trailingIcon,
  type = "button",
  ...props
}: ButtonProps) {
  const isPlainVariant = variant === "plain" || variant === "plainPrimary" || variant === "plainDanger";
  const sizeClassName = isPlainVariant ? "min-h-11 px-0 text-[0.84rem] leading-[1.2] md:min-h-7" : SIZE_STYLES[size];

  return (
    <button
      type={type}
      className={cx(
        "inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 whitespace-nowrap rounded-full border font-medium transition focus-visible:outline-none focus-visible:ring-0 disabled:cursor-not-allowed disabled:opacity-60",
        isPlainVariant ? undefined : "shadow-[var(--dashboard-shadow-soft)]",
        VARIANT_STYLES[variant],
        sizeClassName,
        ICON_STYLES[size],
        className,
      )}
      {...props}
    >
      {leadingIcon ? <span className="shrink-0">{leadingIcon}</span> : null}
      <span>{children}</span>
      {trailingIcon ? <span className="shrink-0">{trailingIcon}</span> : null}
    </button>
  );
}
