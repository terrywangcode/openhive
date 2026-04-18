"use client";

import type { KeyboardEvent, ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import { cx } from "./cx";
import { Tooltip } from "./tooltip";

export type DataTableColumn<Row> = {
  key: string;
  header: ReactNode;
  width?: string;
  align?: "left" | "right";
  className?: string;
  renderCell: (row: Row) => ReactNode;
};

export function DataTable<Row>({
  columns,
  rows,
  getRowKey,
  ariaLabel,
  className,
  density = "default",
  onRowClick,
  isRowActive,
  rowClassName,
  renderExpandedContent,
}: {
  columns: DataTableColumn<Row>[];
  rows: Row[];
  getRowKey: (row: Row) => string;
  ariaLabel: string;
  className?: string;
  density?: "default" | "compact";
  onRowClick?: (row: Row) => void;
  isRowActive?: (row: Row) => boolean;
  rowClassName?: (row: Row) => string | undefined;
  renderExpandedContent?: (row: Row) => ReactNode;
}) {
  const wrapperRadius = density === "compact" ? "rounded-[1rem]" : "rounded-[1.5rem]";
  const headerCellClassName = density === "compact"
    ? "border-b border-[var(--border-subtle)] px-3 py-2.5 font-semibold first:rounded-tl-[1rem] last:rounded-tr-[1rem]"
    : "border-b border-[var(--border-subtle)] px-4 py-3 font-semibold first:rounded-tl-[1.5rem] last:rounded-tr-[1.5rem]";
  const dataCellClassName = density === "compact"
    ? "border-b border-[var(--border-subtle)] px-3 py-3 align-top"
    : "border-b border-[var(--border-subtle)] px-4 py-4 align-top";
  const expandedCellClassName = density === "compact"
    ? "border-b border-[var(--border-subtle)] px-3 py-3"
    : "border-b border-[var(--border-subtle)] px-4 py-4";

  return (
    <div className={cx("overflow-hidden border border-[var(--border-subtle)]", wrapperRadius, className)}>
      <div className="overflow-hidden">
        <table aria-label={ariaLabel} className="min-w-full table-fixed border-separate border-spacing-0 text-left text-sm">
          <thead
            className={cx(
              "bg-[var(--surface-panel-muted)] uppercase text-[var(--text-tertiary)]",
              density === "compact" ? "text-[10px] tracking-[0.16em]" : "text-[11px] tracking-[0.18em]",
            )}
          >
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  className={cx(
                    headerCellClassName,
                    column.align === "right" ? "text-right" : "text-left",
                    column.width,
                    column.className,
                  )}
                >
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const rowKey = getRowKey(row);
              const expandedContent = renderExpandedContent?.(row);
              const active = isRowActive?.(row) ?? false;
              const interactive = Boolean(onRowClick);

              return (
                <FragmentRow key={rowKey}>
                  <tr
                    aria-selected={interactive ? active : undefined}
                    data-active={active ? "true" : undefined}
                    onClick={onRowClick ? () => onRowClick(row) : undefined}
                    onKeyDown={onRowClick ? (event) => handleRowKeyDown(event, () => onRowClick(row)) : undefined}
                    tabIndex={onRowClick ? 0 : undefined}
                    className={cx(
                      "bg-[var(--surface-panel)] align-top transition",
                      interactive ? "cursor-pointer hover:bg-[var(--surface-panel-muted)] focus-visible:outline-none focus-visible:ring-0" : undefined,
                      active ? "bg-[var(--surface-panel-tint)]" : undefined,
                      rowClassName?.(row),
                    )}
                  >
                    {columns.map((column, columnIndex) => (
                      <td
                        key={`${rowKey}-${column.key}`}
                        className={cx(
                          dataCellClassName,
                          column.align === "right" ? "text-right" : "text-left",
                          column.width,
                          columnIndex === columns.length - 1 ? "w-px" : undefined,
                          column.className,
                        )}
                      >
                        {column.renderCell(row)}
                      </td>
                    ))}
                  </tr>
                  {expandedContent ? (
                    <tr className="bg-[var(--surface-panel-muted)]">
                      <td colSpan={columns.length} className={expandedCellClassName}>
                        {expandedContent}
                      </td>
                    </tr>
                  ) : null}
                </FragmentRow>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function FragmentRow({ children }: { children: ReactNode }) {
  return <>{children}</>;
}

function handleRowKeyDown(event: KeyboardEvent<HTMLTableRowElement>, onActivate: () => void) {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    onActivate();
  }
}

export function DataCellText({
  primary,
  secondary,
  primaryTruncate = false,
  secondaryTruncate = false,
  primaryMono = false,
  secondaryMono = false,
  align = "left",
  className,
}: {
  primary: string;
  secondary?: string;
  primaryTruncate?: boolean;
  secondaryTruncate?: boolean;
  primaryMono?: boolean;
  secondaryMono?: boolean;
  align?: "left" | "right";
  className?: string;
}) {
  return (
    <div className={cx("min-w-0", align === "right" ? "text-right" : "text-left", className)}>
      <div
        className={cx(
          "text-sm font-medium text-[var(--text-primary)]",
          primaryTruncate ? undefined : "[overflow-wrap:anywhere]",
          primaryMono ? "font-mono text-xs" : undefined,
        )}
      >
        {primaryTruncate ? <TruncatedText>{primary}</TruncatedText> : primary}
      </div>
      {secondary ? (
        <div
          className={cx(
            "mt-1 text-xs text-[var(--text-secondary)]",
            secondaryTruncate ? undefined : "[overflow-wrap:anywhere]",
            secondaryMono ? "font-mono" : undefined,
          )}
        >
          {secondaryTruncate ? <TruncatedText>{secondary}</TruncatedText> : secondary}
        </div>
      ) : null}
    </div>
  );
}

export function TruncatedText({
  children,
  className,
  tooltipContent,
}: {
  children: string;
  className?: string;
  tooltipContent?: ReactNode;
}) {
  const textRef = useRef<HTMLSpanElement>(null);
  const [isOverflowing, setIsOverflowing] = useState(false);

  useEffect(() => {
    const element = textRef.current;
    if (!element) {
      return;
    }

    const updateOverflow = () => {
      setIsOverflowing(element.scrollWidth > element.clientWidth + 1);
    };

    updateOverflow();
    window.addEventListener("resize", updateOverflow);

    return () => {
      window.removeEventListener("resize", updateOverflow);
    };
  }, [children]);

  const content = (
    <span ref={textRef} className={cx("block min-w-0 truncate", className)}>
      {children}
    </span>
  );

  return isOverflowing ? <Tooltip content={tooltipContent ?? children}>{content}</Tooltip> : content;
}
