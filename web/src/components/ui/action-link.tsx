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
    "h-11 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-[13px] text-[0.84rem] leading-[1.2] font-medium text-[var(--text-primary)] shadow-[var(--dashboard-shadow-soft)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)] md:h-8 md:px-[11px]",
  accent:
    "h-11 rounded-full border border-[var(--text-primary)] bg-[var(--text-primary)] px-[13px] text-[0.84rem] leading-[1.2] font-medium text-white shadow-[var(--dashboard-shadow-soft)] hover:bg-black hover:border-black md:h-8 md:px-[11px]",
};

const ICON_STYLES = "[&_svg]:h-[14px] [&_svg]:w-[14px] [&_svg]:shrink-0";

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
        "inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 whitespace-nowrap transition focus-visible:outline-none focus-visible:ring-0",
        ICON_STYLES,
        VARIANT_STYLES[variant],
        className,
      )}
      {...props}
    >
      {leadingIcon ? <span className="shrink-0">{leadingIcon}</span> : null}
      <span>{children}</span>
      {trailingIcon ? <span className="shrink-0">{trailingIcon}</span> : null}
    </Link>
  );
}
