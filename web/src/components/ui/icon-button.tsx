import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

type IconButtonTone = "default" | "muted";

const TONE_STYLES: Record<IconButtonTone, string> = {
  default:
    "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
  muted:
    "border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel)] hover:text-[var(--text-primary)]",
};

export type IconButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  icon: ReactNode;
  tone?: IconButtonTone;
};

export function IconButton({
  className,
  icon,
  tone = "default",
  type = "button",
  ...props
}: IconButtonProps) {
  return (
    <button
      type={type}
      className={cx(
        "inline-flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-full border shadow-[var(--dashboard-shadow-soft)] transition focus-visible:outline-none focus-visible:ring-0 disabled:cursor-not-allowed disabled:opacity-60 md:h-[30px] md:w-[30px] [&_svg]:h-[14px] [&_svg]:w-[14px]",
        TONE_STYLES[tone],
        className,
      )}
      {...props}
    >
      {icon}
    </button>
  );
}
