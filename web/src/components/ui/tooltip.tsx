import type { ReactNode } from "react";
import { cx } from "./cx";

export function Tooltip({
  content,
  children,
  className,
}: {
  content: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span className={cx("group relative inline-flex", className)}>
      {children}
      <span className="pointer-events-none absolute left-1/2 top-full z-30 mt-2 hidden w-max max-w-64 -translate-x-1/2 rounded-2xl border border-[var(--border-subtle)] bg-[var(--text-primary)] px-3 py-2 text-xs leading-5 text-white shadow-[var(--dashboard-shadow-raised)] group-hover:block group-focus-within:block">
        {content}
      </span>
    </span>
  );
}
