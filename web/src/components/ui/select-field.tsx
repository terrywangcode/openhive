import type { SelectHTMLAttributes } from "react";
import { cx } from "./cx";
import { FIELD_BASE_STYLES, FIELD_HELPER_STYLES, FIELD_LABEL_STYLES, FIELD_SIZE_STYLES, type FieldSize } from "./field-styles";

export type SelectOption = {
  value: string;
  label: string;
};

export function SelectField({
  label,
  options,
  helperText,
  className,
  containerClassName,
  controlSize = "md",
  hideLabel = false,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & {
  label: string;
  options: SelectOption[];
  helperText?: string;
  containerClassName?: string;
  controlSize?: FieldSize;
  hideLabel?: boolean;
}) {
  return (
    <label className={cx("block", containerClassName)}>
      <span className={cx(FIELD_LABEL_STYLES, hideLabel ? "sr-only" : undefined)}>{label}</span>
      <select
        className={cx(
          FIELD_BASE_STYLES,
          FIELD_SIZE_STYLES[controlSize],
          "cursor-pointer pr-9",
          className,
        )}
        {...props}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      {helperText ? <span className={FIELD_HELPER_STYLES}>{helperText}</span> : null}
    </label>
  );
}
