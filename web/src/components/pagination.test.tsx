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
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("calls onPageChange with next page when → is clicked", async () => {
    const onChange = vi.fn();
    render(<Pagination page={1} pageSize={20} total={60} onPageChange={onChange} />);
    await userEvent.click(screen.getByText("→"));
    expect(onChange).toHaveBeenCalledWith(2);
  });

  it("calls onPageChange with prev page when ← is clicked", async () => {
    const onChange = vi.fn();
    render(<Pagination page={2} pageSize={20} total={60} onPageChange={onChange} />);
    await userEvent.click(screen.getByText("←"));
    expect(onChange).toHaveBeenCalledWith(1);
  });

  it("← is disabled on first page", () => {
    render(<Pagination page={1} pageSize={20} total={60} onPageChange={() => {}} />);
    const prev = screen.getByText("←");
    expect(prev).toBeDisabled();
  });

  it("→ is disabled on last page", () => {
    render(<Pagination page={3} pageSize={20} total={60} onPageChange={() => {}} />);
    const next = screen.getByText("→");
    expect(next).toBeDisabled();
  });

  it("clicking a specific page number calls onPageChange", async () => {
    const onChange = vi.fn();
    render(<Pagination page={1} pageSize={20} total={60} onPageChange={onChange} />);
    await userEvent.click(screen.getByText("2"));
    expect(onChange).toHaveBeenCalledWith(2);
  });

  it("shows item count range", () => {
    render(<Pagination page={2} pageSize={20} total={60} onPageChange={() => {}} />);
    expect(screen.getByText("21–40 of 60")).toBeInTheDocument();
  });
});
