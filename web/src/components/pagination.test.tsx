import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Pagination } from "./pagination";

describe("Pagination", () => {
  it("renders nothing when total fits in one page", () => {
    const { container } = render(
      <Pagination page={1} pageSize={20} total={15} onPageChange={() => {}} />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("renders page buttons for multi-page results", () => {
    render(<Pagination page={1} pageSize={20} total={60} onPageChange={() => {}} />);
    expect(screen.getByRole("button", { name: "Page 1" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Page 2" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Page 3" })).toBeInTheDocument();
  });

  it("calls onPageChange with next page when the next control is clicked", async () => {
    const onChange = vi.fn();
    render(<Pagination page={1} pageSize={20} total={60} onPageChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(onChange).toHaveBeenCalledWith(2);
  });

  it("calls onPageChange with prev page when the previous control is clicked", async () => {
    const onChange = vi.fn();
    render(<Pagination page={2} pageSize={20} total={60} onPageChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "Previous page" }));
    expect(onChange).toHaveBeenCalledWith(1);
  });

  it("previous page is disabled on the first page", () => {
    render(<Pagination page={1} pageSize={20} total={60} onPageChange={() => {}} />);
    expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
  });

  it("next page is disabled on the last page", () => {
    render(<Pagination page={3} pageSize={20} total={60} onPageChange={() => {}} />);
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
  });

  it("clicking a specific page number calls onPageChange", async () => {
    const onChange = vi.fn();
    render(<Pagination page={1} pageSize={20} total={60} onPageChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "Page 2" }));
    expect(onChange).toHaveBeenCalledWith(2);
  });

  it("shows item count range", () => {
    render(<Pagination page={2} pageSize={20} total={60} onPageChange={() => {}} />);
    expect(screen.getByText("21-40 of 60 records")).toBeInTheDocument();
  });
});
