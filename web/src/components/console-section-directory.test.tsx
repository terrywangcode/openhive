import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ConsoleSectionDirectory } from "./console-section-directory";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";

describe("ConsoleSectionDirectory", () => {
  it("renders in-page section shortcuts with shared dashboard copy", () => {
    render(
      <DashboardLanguageProvider>
        <ConsoleSectionDirectory
          title="Configuration directory"
          description="Jump directly to the section you need."
          items={[
            {
              id: "project-ai-settings",
              title: "Project AI Settings",
              description: "Manage project-level profile policy.",
            },
            {
              id: "project-channels",
              title: "Channels",
              description: "Wire up inbound project channels.",
            },
          ]}
        />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByText("Configuration directory")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Project AI Settings", level: 3 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Channels", level: 3 })).toBeInTheDocument();

    const jumpLinks = screen.getAllByRole("link", { name: /Jump to section:/ });
    expect(jumpLinks[0]).toHaveAttribute("href", "#project-ai-settings");
    expect(jumpLinks[1]).toHaveAttribute("href", "#project-channels");
  });
});
