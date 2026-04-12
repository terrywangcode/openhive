import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TablePagination } from "./table-pagination";

describe("TablePagination", () => {
  it("renders a compact range summary with the provided item label", () => {
    render(
      <TablePagination
        page={2}
        pageSize={10}
        total={45}
        itemLabel="changes"
        onPageChange={() => {}}
      />,
    );

    expect(screen.getByText("11-20 of 45 changes")).toBeInTheDocument();
  });

  it("skips the overflow marker when the result set is short", () => {
    render(
      <TablePagination
        page={2}
        pageSize={10}
        total={30}
        onPageChange={() => {}}
      />,
    );

    expect(screen.queryByText("...")).not.toBeInTheDocument();
  });

  it("calls onPageChange when a numbered page is clicked", async () => {
    const onPageChange = vi.fn();
    render(
      <TablePagination
        page={2}
        pageSize={10}
        total={90}
        onPageChange={onPageChange}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Page 3" }));
    expect(onPageChange).toHaveBeenCalledWith(3);
  });
});
