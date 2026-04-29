import type { HTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

type SurfaceTone = "default" | "muted" | "tint";
type SurfacePadding = "none" | "compact" | "default" | "spacious";
type SurfaceElement = "div" | "section" | "article";

const TONE_STYLES: Record<SurfaceTone, string> = {
  default: "bg-[var(--surface-panel)]",
  muted: "bg-[var(--surface-panel-muted)]",
  tint: "bg-[var(--surface-panel-tint)]",
};

const PADDING_STYLES: Record<SurfacePadding, string> = {
  none: "p-0",
  compact: "p-4",
  default: "p-5 sm:p-6",
  spacious: "p-6 sm:p-8",
};

export type SurfaceProps = HTMLAttributes<HTMLElement> & {
  as?: SurfaceElement;
  tone?: SurfaceTone;
  padding?: SurfacePadding;
  children: ReactNode;
};

export function Surface({
  as = "section",
  tone = "default",
  padding = "default",
  className,
  children,
  ...props
}: SurfaceProps) {
  const Component = as;

  return (
    <Component
      className={cx(
        "rounded-[1.5rem] border border-[var(--border-subtle)] shadow-[var(--dashboard-shadow-soft)]",
        TONE_STYLES[tone],
        PADDING_STYLES[padding],
        className,
      )}
      {...props}
    >
      {children}
    </Component>
  );
}
