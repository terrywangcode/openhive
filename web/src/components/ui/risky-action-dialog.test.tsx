import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RiskyActionDialog } from "./risky-action-dialog";

describe("RiskyActionDialog", () => {
  it("supports keyboard close and cancel actions", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();

    render(
      <RiskyActionDialog
        open
        title="Delete Scout"
        description="Remove this Scout from the project."
        targetValue="scout-01"
        consequences={["Routing history stays visible in audit.", "New work stops immediately."]}
        onClose={onClose}
        onConfirm={vi.fn()}
        confirmLabel="Delete Scout"
        pendingLabel="Deleting Scout..."
      />,
    );

    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.getByText("scout-01")).toBeInTheDocument();
    expect(screen.getByText("Routing history stays visible in audit.")).toBeInTheDocument();
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("shows pending state during submit and closes on success", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    let resolveConfirm: (() => void) | undefined;
    const onConfirm = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveConfirm = resolve;
        }),
    );

    render(
      <RiskyActionDialog
        open
        title="Reject governed change"
        description="Reject this governed change package."
        onClose={onClose}
        onConfirm={onConfirm}
        confirmLabel="Reject change"
        pendingLabel="Rejecting..."
        tone="approve"
      />,
    );

    await user.click(screen.getByRole("button", { name: "Reject change" }));

    expect(onConfirm).toHaveBeenCalledWith({ reason: "" });
    expect(screen.getByRole("button", { name: "Rejecting..." })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();

    if (!resolveConfirm) {
      throw new Error("Expected confirm handler to capture the dialog resolver.");
    }
    resolveConfirm();

    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
  });

  it("validates confirmation inputs and surfaces async errors", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn(async () => {
      throw new Error("Gateway rejected this action.");
    });

    render(
      <RiskyActionDialog
        open
        title="Clear managed secret"
        description="Remove the gateway-managed provider secret."
        onClose={vi.fn()}
        onConfirm={onConfirm}
        confirmLabel="Clear secret"
        pendingLabel="Clearing..."
        reasonLabel="Operator note"
        reasonRequired
        reasonValidationMessage="Explain why the secret is being cleared."
        confirmationPhrase="clear provider secret"
        confirmationLabel="Type the confirmation phrase"
        confirmationValidationMessage="Type the confirmation phrase exactly."
      />,
    );

    await user.click(screen.getByRole("button", { name: "Clear secret" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Explain why the secret is being cleared.");
    expect(onConfirm).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Operator note"), "Credential rotated upstream.");
    await user.click(screen.getByRole("button", { name: "Clear secret" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Type the confirmation phrase exactly.");
    expect(onConfirm).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Type the confirmation phrase"), "clear provider secret");
    await user.click(screen.getByRole("button", { name: "Clear secret" }));

    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith({ reason: "Credential rotated upstream." }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Gateway rejected this action."));
  });

  it("keeps confirm disabled when the caller marks the action unavailable", () => {
    render(
      <RiskyActionDialog
        open
        title="Archive project"
        description="Archive this project."
        onClose={vi.fn()}
        onConfirm={vi.fn()}
        confirmLabel="Archive project"
        pendingLabel="Archiving..."
        confirmDisabled
      />,
    );

    expect(screen.getByRole("button", { name: "Archive project" })).toBeDisabled();
  });
});
