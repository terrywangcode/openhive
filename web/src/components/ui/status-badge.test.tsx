import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusBadge } from "./status-badge";

describe("StatusBadge", () => {
  it("renders the label and exposes the tone", () => {
    render(<StatusBadge label="Healthy" tone="success" />);
    const badge = screen.getByText("Healthy").closest("span[data-tone]");

    expect(badge).toHaveAttribute("data-tone", "success");
  });

  it("can hide the dot when requested", () => {
    render(<StatusBadge label="Paused" tone="warning" showDot={false} />);
    const badge = screen.getByText("Paused").closest("span[data-tone]");

    expect(badge?.querySelector("[aria-hidden='true']")).toBeNull();
  });
});
