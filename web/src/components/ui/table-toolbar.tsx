import type { ReactNode } from "react";
import { cx } from "./cx";

export function TableToolbar({
  leading,
  trailing,
  children,
  className,
  filtersClassName,
}: {
  leading?: ReactNode;
  trailing?: ReactNode;
  children?: ReactNode;
  className?: string;
  filtersClassName?: string;
}) {
  return (
    <section className={cx("space-y-4", className)}>
      {leading || trailing ? (
        <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
          <div className="min-w-0">{leading}</div>
          {trailing ? <div className="flex shrink-0 flex-wrap items-center gap-2">{trailing}</div> : null}
        </div>
      ) : null}
      {children ? (
        <div className={cx("grid gap-3 md:grid-cols-2 xl:grid-cols-6", filtersClassName)}>{children}</div>
      ) : null}
    </section>
  );
}
