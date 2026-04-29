import { cx } from "./cx";

interface TablePaginationProps {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
  className?: string;
  itemLabel?: string;
}

export function TablePagination({
  page,
  pageSize,
  total,
  onPageChange,
  className,
  itemLabel = "records",
}: TablePaginationProps) {
  const totalPages = Math.ceil(total / pageSize);
  if (totalPages <= 1) {
    return null;
  }

  const pages: Array<number | "..."> = [];
  for (let current = 1; current <= totalPages; current += 1) {
    if (current === 1 || current === totalPages || Math.abs(current - page) <= 1) {
      pages.push(current);
    } else if (pages[pages.length - 1] !== "...") {
      pages.push("...");
    }
  }

  const rangeStart = Math.min((page - 1) * pageSize + 1, total);
  const rangeEnd = Math.min(page * pageSize, total);

  return (
    <div className={cx("flex flex-col gap-3 border-t border-[var(--border-subtle)] pt-4 sm:flex-row sm:items-center sm:justify-between", className)}>
      <span className="text-sm text-[var(--text-secondary)]">
        {rangeStart}-{rangeEnd} of {total} {itemLabel}
      </span>
      <div className="flex flex-wrap items-center gap-1">
        <PageButton
          label="<"
          ariaLabel="Previous page"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
        />
        {pages.map((item, index) => item === "..." ? (
          <span key={`ellipsis-${index}`} className="px-2 py-1 text-sm text-[var(--text-tertiary)]">
            ...
          </span>
        ) : (
          <PageButton
            key={item}
            label={String(item)}
            active={item === page}
            ariaLabel={`Page ${item}`}
            onClick={() => onPageChange(item)}
          />
        ))}
        <PageButton
          label=">"
          ariaLabel="Next page"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
        />
      </div>
    </div>
  );
}

function PageButton({
  label,
  ariaLabel,
  active = false,
  disabled = false,
  onClick,
}: {
  label: string;
  ariaLabel: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={ariaLabel}
      disabled={disabled}
      onClick={onClick}
      className={cx(
        "inline-flex h-11 min-w-11 cursor-pointer items-center justify-center rounded-full border px-[13px] text-[0.84rem] font-medium leading-[1.2] shadow-[var(--dashboard-shadow-soft)] transition focus-visible:outline-none focus-visible:ring-0 disabled:cursor-not-allowed disabled:opacity-45 md:h-8 md:min-w-8 md:px-[11px]",
        active
          ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-white"
          : "border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-primary)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-panel-muted)] hover:text-[var(--text-primary)]",
      )}
    >
      {label}
    </button>
  );
}
