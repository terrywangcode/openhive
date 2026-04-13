export const FIELD_LABEL_STYLES = "mb-1.5 block text-sm font-medium text-[var(--text-secondary)]";

export const FIELD_HELPER_STYLES = "mt-1.5 block text-xs text-[var(--text-tertiary)]";

export const FIELD_BASE_STYLES =
  "w-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] text-[var(--text-primary)] transition outline-none hover:border-[var(--border-strong)] focus:border-[var(--border-strong)] focus:bg-[#fbfbf9] focus:shadow-[0_0_0_3px_rgba(17,23,20,0.04)]";

export const FIELD_SIZE_STYLES = {
  sm: "h-8 rounded-full px-[11px] text-[0.84rem] leading-[1.2]",
  md: "min-h-10 rounded-[1rem] px-3.5 py-2.5 text-sm",
} as const;

export type FieldSize = keyof typeof FIELD_SIZE_STYLES;
