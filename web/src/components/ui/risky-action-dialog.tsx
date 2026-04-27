"use client";

import { useState } from "react";
import { Button } from "./button";
import { FIELD_BASE_STYLES, FIELD_HELPER_STYLES, FIELD_LABEL_STYLES, FIELD_SIZE_STYLES } from "./field-styles";
import { Modal } from "./modal";
import { TextField } from "./text-field";

type RiskyActionDialogTone = "danger" | "approve" | "retry";

type RiskyActionDialogSubmitPayload = {
  reason: string;
};

const CONFIRM_VARIANTS = {
  danger: "danger",
  approve: "primary",
  retry: "warning",
} as const;

export function RiskyActionDialog({
  open,
  ...props
}: {
  open: boolean;
  title: string;
  description: string;
  onClose: () => void;
  onConfirm: (payload: RiskyActionDialogSubmitPayload) => Promise<void> | void;
  confirmLabel: string;
  pendingLabel: string;
  cancelLabel?: string;
  tone?: RiskyActionDialogTone;
  targetLabel?: string;
  targetValue?: string;
  consequences?: string[];
  reasonLabel?: string;
  reasonPlaceholder?: string;
  reasonRequired?: boolean;
  reasonHelperText?: string;
  reasonValidationMessage?: string;
  confirmationLabel?: string;
  confirmationPlaceholder?: string;
  confirmationPhrase?: string;
  confirmationValidationMessage?: string;
  confirmDisabled?: boolean;
  errorFallbackMessage?: string;
}) {
  if (!open) {
    return null;
  }

  return <RiskyActionDialogContent open={open} {...props} />;
}

function RiskyActionDialogContent({
  open,
  title,
  description,
  onClose,
  onConfirm,
  confirmLabel,
  pendingLabel,
  cancelLabel = "Cancel",
  tone = "danger",
  targetLabel,
  targetValue,
  consequences = [],
  reasonLabel,
  reasonPlaceholder,
  reasonRequired = false,
  reasonHelperText,
  reasonValidationMessage = "Add a reason before continuing.",
  confirmationLabel,
  confirmationPlaceholder,
  confirmationPhrase,
  confirmationValidationMessage = "Enter the confirmation phrase to continue.",
  confirmDisabled = false,
  errorFallbackMessage = "This action could not be completed.",
}: {
  open: boolean;
  title: string;
  description: string;
  onClose: () => void;
  onConfirm: (payload: RiskyActionDialogSubmitPayload) => Promise<void> | void;
  confirmLabel: string;
  pendingLabel: string;
  cancelLabel?: string;
  tone?: RiskyActionDialogTone;
  targetLabel?: string;
  targetValue?: string;
  consequences?: string[];
  reasonLabel?: string;
  reasonPlaceholder?: string;
  reasonRequired?: boolean;
  reasonHelperText?: string;
  reasonValidationMessage?: string;
  confirmationLabel?: string;
  confirmationPlaceholder?: string;
  confirmationPhrase?: string;
  confirmationValidationMessage?: string;
  confirmDisabled?: boolean;
  errorFallbackMessage?: string;
}) {
  const [reason, setReason] = useState("");
  const [confirmationInput, setConfirmationInput] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  function handleClose() {
    if (isSubmitting) {
      return;
    }
    onClose();
  }

  async function handleConfirm() {
    if (confirmDisabled || isSubmitting) {
      return;
    }

    const trimmedReason = reason.trim();
    if (reasonRequired && trimmedReason.length === 0) {
      setLocalError(reasonValidationMessage);
      return;
    }

    if (confirmationPhrase && confirmationInput.trim() !== confirmationPhrase) {
      setLocalError(confirmationValidationMessage);
      return;
    }

    setLocalError(null);
    setIsSubmitting(true);

    try {
      await onConfirm({ reason: trimmedReason });
      onClose();
    } catch (error) {
      setLocalError(error instanceof Error && error.message.length > 0 ? error.message : errorFallbackMessage);
      setIsSubmitting(false);
      return;
    }

    setIsSubmitting(false);
  }

  return (
    <Modal
      open={open}
      title={title}
      description={description}
      onClose={handleClose}
      footer={(
        <>
          <Button type="button" variant="secondary" onClick={handleClose} disabled={isSubmitting}>
            {cancelLabel}
          </Button>
          <Button
            type="button"
            variant={CONFIRM_VARIANTS[tone]}
            onClick={() => {
              void handleConfirm();
            }}
            disabled={confirmDisabled || isSubmitting}
          >
            {isSubmitting ? pendingLabel : confirmLabel}
          </Button>
        </>
      )}
    >
      <div className="space-y-4">
        {targetValue ? (
          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
              {targetLabel ?? "Target"}
            </p>
            <p className="mt-2 break-all text-sm font-medium text-[var(--text-primary)]">{targetValue}</p>
          </div>
        ) : null}

        {consequences.length > 0 ? (
          <div className="rounded-[1rem] border border-amber-200 bg-amber-50/80 px-4 py-3">
            <ul className="space-y-2 text-sm leading-6 text-amber-950">
              {consequences.map((consequence) => (
                <li key={consequence} className="flex gap-2">
                  <span aria-hidden="true">-</span>
                  <span>{consequence}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {reasonLabel ? (
          <label className="block">
            <span className={FIELD_LABEL_STYLES}>{reasonLabel}</span>
            <textarea
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder={reasonPlaceholder}
              rows={4}
              className={`${FIELD_BASE_STYLES} ${FIELD_SIZE_STYLES.md} resize-y`}
            />
            {reasonHelperText ? <span className={FIELD_HELPER_STYLES}>{reasonHelperText}</span> : null}
          </label>
        ) : null}

        {confirmationPhrase ? (
          <TextField
            label={confirmationLabel ?? "Confirmation phrase"}
            value={confirmationInput}
            onChange={(event) => setConfirmationInput(event.target.value)}
            placeholder={confirmationPlaceholder}
            autoComplete="off"
            spellCheck={false}
          />
        ) : null}

        {localError ? (
          <div
            role="alert"
            className="rounded-[1rem] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            {localError}
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
