import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import { ProjectEntityRegistrySettingsSection } from "./project-entity-registry-settings-section";

const { projectsApi } = vi.hoisted(() => ({
  projectsApi: {
    listEntities: vi.fn(),
    createEntity: vi.fn(),
    updateEntity: vi.fn(),
    createEntityAlias: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({ projectsApi }));

const entityPage = {
  total_count: 1,
  items: [
    {
      entity_id: "ent_1",
      project_id: "proj-123",
      entity_type: "brand",
      entity_key: "own",
      display_name: "Own Brand",
      attributes: { tier: "strategic" },
      status: "active",
      aliases: [
        {
          alias_id: "1",
          project_id: "proj-123",
          entity_id: "ent_1",
          alias: "Own",
          locale: "en",
          source: "fixture",
        },
      ],
    },
  ],
};

describe("ProjectEntityRegistrySettingsSection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    projectsApi.listEntities.mockResolvedValue(entityPage);
    projectsApi.createEntity.mockResolvedValue({
      entity_id: "ent_2",
      project_id: "proj-123",
      entity_type: "competitor",
      entity_key: "rival",
      display_name: "Rival Brand",
      attributes: {},
      status: "active",
      aliases: [],
    });
    projectsApi.createEntityAlias.mockResolvedValue({
      alias_id: "2",
      project_id: "proj-123",
      entity_id: "ent_2",
      alias: "Rival",
      locale: null,
      source: "dashboard",
    });
    projectsApi.updateEntity.mockResolvedValue({
      ...entityPage.items[0],
      status: "inactive",
    });
  });

  it("renders entities and aliases without exposing secret fields", async () => {
    renderWithProviders(<ProjectEntityRegistrySettingsSection projectId="proj-123" />);

    expect(await screen.findByText("Own Brand")).toBeInTheDocument();
    expect(screen.getByText("Own")).toBeInTheDocument();
    expect(screen.getByText(/Raw credentials, tokens, and secrets do not belong/)).toBeInTheDocument();
    expect(screen.queryByText(/api_key/i)).not.toBeInTheDocument();
  });

  it("creates an entity and optional alias through the project API", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ProjectEntityRegistrySettingsSection projectId="proj-123" />);

    await user.type(await screen.findByLabelText("Entity type"), "competitor");
    await user.type(screen.getByLabelText("Entity key"), "rival");
    await user.type(screen.getByLabelText("Display name"), "Rival Brand");
    await user.type(screen.getByLabelText("Initial alias"), "Rival");
    await user.click(screen.getByRole("button", { name: "Create entity" }));

    await waitFor(() => {
      expect(projectsApi.createEntity).toHaveBeenCalledWith("proj-123", {
        entity_type: "competitor",
        entity_key: "rival",
        display_name: "Rival Brand",
        attributes: {},
        status: "active",
      });
      expect(projectsApi.createEntityAlias).toHaveBeenCalledWith("proj-123", "ent_2", {
        alias: "Rival",
        source: "dashboard",
      });
    });
  });

  it("toggles entity status without changing entity identity", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ProjectEntityRegistrySettingsSection projectId="proj-123" />);

    await screen.findByText("Own Brand");
    await user.click(screen.getByRole("button", { name: "Deactivate" }));

    await waitFor(() => {
      expect(projectsApi.updateEntity).toHaveBeenCalledWith("proj-123", "ent_1", {
        status: "inactive",
      });
    });
  });
});

function renderWithProviders(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <DashboardLanguageProvider>{ui}</DashboardLanguageProvider>
    </QueryClientProvider>,
  );
}
