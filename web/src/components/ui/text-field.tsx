import type { InputHTMLAttributes } from "react";
import { cx } from "./cx";
import { FIELD_BASE_STYLES, FIELD_HELPER_STYLES, FIELD_LABEL_STYLES, FIELD_SIZE_STYLES, type FieldSize } from "./field-styles";

export function TextField({
  label,
  helperText,
  className,
  containerClassName,
  inputClassName,
  mono = false,
  controlSize = "md",
  hideLabel = false,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  helperText?: string;
  containerClassName?: string;
  inputClassName?: string;
  mono?: boolean;
  controlSize?: FieldSize;
  hideLabel?: boolean;
}) {
  return (
    <label className={cx("block", containerClassName)}>
      <span className={cx(FIELD_LABEL_STYLES, hideLabel ? "sr-only" : undefined)}>{label}</span>
      <input
        className={cx(
          FIELD_BASE_STYLES,
          FIELD_SIZE_STYLES[controlSize],
          mono ? "font-mono text-xs" : undefined,
          className,
          inputClassName,
        )}
        {...props}
      />
      {helperText ? <span className={FIELD_HELPER_STYLES}>{helperText}</span> : null}
    </label>
  );
}
