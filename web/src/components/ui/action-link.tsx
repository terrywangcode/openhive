import Link, { type LinkProps } from "next/link";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

type ActionLinkVariant = "inline" | "subtle" | "accent";

type ActionLinkProps = LinkProps &
  Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> & {
    variant?: ActionLinkVariant;
    leadingIcon?: ReactNode;
    trailingIcon?: ReactNode;
  };

const VARIANT_STYLES: Record<ActionLinkVariant, string> = {
  inline: "text-[var(--text-primary)] underline-offset-4 hover:underline",
  subtle:
    "rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-1.5 text-sm font-medium text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]",
  accent:
    "rounded-full border border-[var(--text-primary)] bg-[var(--text-primary)] px-3 py-1.5 text-sm font-medium text-white hover:bg-black hover:border-black",
};

export function ActionLink({
  className,
  children,
  variant = "inline",
  leadingIcon,
  trailingIcon,
  ...props
}: ActionLinkProps) {
  return (
    <Link
      className={cx(
        "inline-flex items-center gap-2 transition focus-visible:outline-none focus-visible:ring-0",
        VARIANT_STYLES[variant],
        className,
      )}
      {...props}
    >
      {leadingIcon}
      <span>{children}</span>
      {trailingIcon}
    </Link>
  );
}
