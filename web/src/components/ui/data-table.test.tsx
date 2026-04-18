import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DataCellText, DataTable } from "./data-table";

describe("DataTable", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders headers and row content", () => {
    render(
      <DataTable
        ariaLabel="Projects"
        columns={[
          { key: "name", header: "Name", renderCell: (row: { name: string }) => row.name },
          { key: "owner", header: "Owner", renderCell: (row: { owner: string }) => row.owner },
        ]}
        rows={[{ name: "Alpha", owner: "Admin" }]}
        getRowKey={(row) => row.name}
      />,
    );

    expect(screen.getByRole("columnheader", { name: "Name" })).toBeInTheDocument();
    expect(screen.getByText("Alpha")).toBeInTheDocument();
    expect(screen.getByText("Admin")).toBeInTheDocument();
  });

  it("supports interactive rows", async () => {
    const onRowClick = vi.fn();
    render(
      <DataTable
        ariaLabel="Projects"
        columns={[{ key: "name", header: "Name", renderCell: (row: { name: string }) => row.name }]}
        rows={[{ name: "Alpha" }]}
        getRowKey={(row) => row.name}
        onRowClick={onRowClick}
      />,
    );

    await userEvent.click(screen.getByRole("row", { name: /Alpha/i }));
    expect(onRowClick).toHaveBeenCalledWith({ name: "Alpha" });
  });

  it("does not force the last column to stay nowrap", () => {
    const { container } = render(
      <DataTable
        ariaLabel="Actions"
        columns={[
          { key: "name", header: "Name", renderCell: (row: { name: string }) => row.name },
          { key: "actions", header: "Actions", renderCell: () => <div>Inspect action buttons</div> },
        ]}
        rows={[{ name: "Alpha" }]}
        getRowKey={(row) => row.name}
      />,
    );

    const bodyCells = container.querySelectorAll("tbody td");
    const lastCell = bodyCells[bodyCells.length - 1];

    expect(lastCell).toHaveClass("w-px");
    expect(lastCell).not.toHaveClass("whitespace-nowrap");
  });

  it("does not rely on an overflow-x scroll wrapper for the primary table layout", () => {
    const { container } = render(
      <DataTable
        ariaLabel="Projects"
        columns={[{ key: "name", header: "Name", renderCell: (row: { name: string }) => row.name }]}
        rows={[{ name: "Alpha" }]}
        getRowKey={(row) => row.name}
      />,
    );

    expect(container.querySelector(".overflow-x-auto")).toBeNull();
  });

  it("lets important mono identifiers wrap instead of truncating by default", () => {
    render(<DataCellText primary="proj-001-with-an-extremely-long-operational-identifier" primaryMono />);

    expect(screen.getByText("proj-001-with-an-extremely-long-operational-identifier")).toHaveClass(
      "[overflow-wrap:anywhere]",
    );
  });

  it("only adds tooltip content for truncated text", () => {
    vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(160);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(80);

    const { rerender } = render(
      <div style={{ width: 80 }}>
        <DataCellText primary="A very long project name" primaryTruncate />
      </div>,
    );

    expect(screen.getAllByText("A very long project name")).toHaveLength(2);

    vi.restoreAllMocks();
    vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(80);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(80);

    rerender(
      <div style={{ width: 80 }}>
        <DataCellText primary="Short name" primaryTruncate />
      </div>,
    );

    expect(screen.getAllByText("Short name")).toHaveLength(1);
  });
});
