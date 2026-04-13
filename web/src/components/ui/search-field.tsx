import type { InputHTMLAttributes } from "react";
import { cx } from "./cx";
import { FIELD_BASE_STYLES, FIELD_LABEL_STYLES, FIELD_SIZE_STYLES, type FieldSize } from "./field-styles";

export function SearchField({
  label,
  className,
  containerClassName,
  controlSize = "md",
  hideLabel = false,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  containerClassName?: string;
  controlSize?: FieldSize;
  hideLabel?: boolean;
}) {
  return (
    <label className={cx("block", containerClassName)}>
      <span className={cx(FIELD_LABEL_STYLES, hideLabel ? "sr-only" : undefined)}>{label}</span>
      <input
        type="search"
        className={cx(
          FIELD_BASE_STYLES,
          FIELD_SIZE_STYLES[controlSize],
          "placeholder:text-[var(--text-tertiary)]",
          className,
        )}
        {...props}
      />
    </label>
  );
}
