import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import { ProjectConnectorSettingsSection } from "./project-connector-settings-section";

const { projectsApi, useAuth } = vi.hoisted(() => ({
  useAuth: vi.fn(() => ({ user: { role: "admin" } })),
  projectsApi: {
    getConnectors: vi.fn(),
    installConnector: vi.fn(),
    createConnectorTargetBinding: vi.fn(),
    updateConnectorTargetBinding: vi.fn(),
    createSourceBinding: vi.fn(),
    updateSourceBinding: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({ projectsApi }));
vi.mock("@/lib/auth-context", () => ({ useAuth }));

const connectorSettings = {
  connectors: [
    {
      connector_id: "fixture.external_action",
      connector_type: "action" as const,
      display_name: "Fixture external action",
      capabilities: ["fixture.external_action.write"],
      credential_classes: ["fixture"],
      supports_dry_run: true,
      supports_idempotency: true,
      supports_status_sync: true,
      external_write: true,
    },
    {
      connector_id: "local_record",
      connector_type: "action" as const,
      display_name: "Local approval record",
      capabilities: ["local_record.action"],
      credential_classes: [],
      supports_dry_run: true,
      supports_idempotency: true,
      supports_status_sync: false,
      external_write: false,
    },
    {
      connector_id: "fixture.publish",
      connector_type: "publish" as const,
      display_name: "Fixture publish",
      capabilities: ["fixture.publish.create"],
      credential_classes: ["fixture"],
      supports_dry_run: true,
      supports_idempotency: true,
      supports_status_sync: true,
      external_write: true,
    },
  ],
  installations: [
    {
      installation_id: "conn_inst_1",
      project_id: "proj-123",
      connector_id: "local_record",
      version: "builtin",
      status: "enabled",
      installed_by: "admin@example.com",
      installed_at: "2026-05-04T09:00:00Z",
      config: {},
      created_at: "2026-05-04T09:00:00Z",
      updated_at: "2026-05-04T09:00:00Z",
    },
    {
      installation_id: "conn_inst_2",
      project_id: "proj-123",
      connector_id: "fixture.publish",
      version: "builtin",
      status: "enabled",
      installed_by: "admin@example.com",
      installed_at: "2026-05-04T09:00:00Z",
      config: {},
      created_at: "2026-05-04T09:00:00Z",
      updated_at: "2026-05-04T09:00:00Z",
    },
  ],
  target_bindings: [
    {
      binding_id: "local_record.default",
      project_id: "proj-123",
      connector_id: "local_record",
      capability_id: "local_record.action",
      target_type: "project_workspace",
      target_ref: { scope: "project_workspace" },
      display_name: "Project workspace approval record",
      allowed_actions: ["record_approved_action"],
      approval_policy_ref: "default.business_action",
      credential_ref: null,
      enabled: true,
    },
  ],
  source_bindings: [
    {
      binding_id: "fixture.source.default",
      project_id: "proj-123",
      connector_id: "fixture.source",
      source_type: "market_signal",
      external_ref: { feed_id: "fixture.default" },
      display_name: "Fixture source",
      pack_ids: ["market_intelligence"],
      entity_hint_config: {},
      enabled: true,
      created_at: "2026-05-04T09:00:00Z",
      updated_at: "2026-05-04T09:00:00Z",
    },
  ],
  boundary_notes: [
    "Connector settings list handles only; raw secrets never leave gateway-controlled storage.",
  ],
};

describe("ProjectConnectorSettingsSection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuth.mockReturnValue({ user: { role: "admin" } });
    projectsApi.getConnectors.mockResolvedValue(connectorSettings);
    projectsApi.installConnector.mockResolvedValue({
      ...connectorSettings.installations[0],
      connector_id: "fixture.external_action",
    });
    projectsApi.createConnectorTargetBinding.mockResolvedValue(connectorSettings.target_bindings[0]);
    projectsApi.updateConnectorTargetBinding.mockResolvedValue({
      ...connectorSettings.target_bindings[0],
      enabled: false,
    });
    projectsApi.createSourceBinding.mockResolvedValue(connectorSettings.source_bindings[0]);
    projectsApi.updateSourceBinding.mockResolvedValue({
      ...connectorSettings.source_bindings[0],
      enabled: false,
    });
  });

  it("renders connector descriptors, target bindings, source bindings, and boundary notes", async () => {
    renderWithProviders(<ProjectConnectorSettingsSection projectId="proj-123" />);

    expect(await screen.findByText("Fixture external action")).toBeInTheDocument();
    expect(screen.getByText("Local approval record")).toBeInTheDocument();
    expect(screen.getByText("Fixture publish")).toBeInTheDocument();
    expect(screen.getAllByText("External write")).toHaveLength(2);
    expect(screen.getByText("Local only")).toBeInTheDocument();
    expect(screen.getByText("Project workspace approval record")).toBeInTheDocument();
    expect(screen.getByText("Source bindings")).toBeInTheDocument();
    expect(screen.getByText("Fixture source")).toBeInTheDocument();
    expect(screen.getByText("Packs: market_intelligence")).toBeInTheDocument();
    expect(screen.getByText(/raw secrets never leave/)).toBeInTheDocument();
  });

  it("lets admins install an available connector descriptor", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ProjectConnectorSettingsSection projectId="proj-123" />);

    await screen.findByText("Fixture external action");
    await user.click(screen.getByRole("button", { name: "Install connector" }));

    await waitFor(() => {
      expect(projectsApi.installConnector).toHaveBeenCalledWith("proj-123", {
        connector_id: "fixture.external_action",
      });
    });
  });

  it("creates the default local record target binding without business-specific target paths", async () => {
    const user = userEvent.setup();
    projectsApi.getConnectors.mockResolvedValue({
      ...connectorSettings,
      target_bindings: [],
    });
    renderWithProviders(<ProjectConnectorSettingsSection projectId="proj-123" />);

    await screen.findByText("No target bindings");
    await user.click(screen.getByRole("button", { name: "Create local record binding" }));

    await waitFor(() => {
      expect(projectsApi.createConnectorTargetBinding).toHaveBeenCalledWith("proj-123", {
        binding_id: "local_record.default",
        connector_id: "local_record",
        capability_id: "local_record.action",
        target_type: "project_workspace",
        target_ref: { scope: "project_workspace" },
        display_name: "Project workspace approval record",
        allowed_actions: ["record_approved_action"],
        approval_policy: { policy_ref: "default.business_action" },
        enabled: true,
      });
    });
  });

  it("creates the fixture publish target binding through the project API layer", async () => {
    const user = userEvent.setup();
    projectsApi.getConnectors.mockResolvedValue({
      ...connectorSettings,
      target_bindings: [connectorSettings.target_bindings[0]],
    });
    renderWithProviders(<ProjectConnectorSettingsSection projectId="proj-123" />);

    await screen.findByRole("button", { name: "Create fixture publish binding" });
    await user.click(screen.getByRole("button", { name: "Create fixture publish binding" }));

    await waitFor(() => {
      expect(projectsApi.createConnectorTargetBinding).toHaveBeenCalledWith("proj-123", {
        binding_id: "fixture.publish.default",
        connector_id: "fixture.publish",
        capability_id: "fixture.publish.create",
        target_type: "fixture_publish_space",
        target_ref: { channel: "fixture.default" },
        display_name: "Fixture publish target",
        allowed_actions: ["publish_artifact"],
        approval_policy: { policy_ref: "default.business_action" },
        enabled: true,
      });
    });
  });

  it("toggles a target binding enabled state", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ProjectConnectorSettingsSection projectId="proj-123" />);

    await screen.findByText("Project workspace approval record");
    await user.click(screen.getAllByRole("button", { name: "Disable" })[0]);

    await waitFor(() => {
      expect(projectsApi.updateConnectorTargetBinding).toHaveBeenCalledWith(
        "proj-123",
        "local_record.default",
        { enabled: false },
      );
    });
  });

  it("creates the fixture source binding through the project API layer", async () => {
    const user = userEvent.setup();
    projectsApi.getConnectors.mockResolvedValue({
      ...connectorSettings,
      source_bindings: [],
    });
    renderWithProviders(<ProjectConnectorSettingsSection projectId="proj-123" />);

    await screen.findByText("No source bindings");
    await user.click(screen.getByRole("button", { name: "Create fixture source binding" }));

    await waitFor(() => {
      expect(projectsApi.createSourceBinding).toHaveBeenCalledWith("proj-123", {
        binding_id: "fixture.source.default",
        connector_id: "fixture.source",
        source_type: "market_signal",
        external_ref: { feed_id: "fixture.default" },
        display_name: "Fixture source",
        pack_ids: ["market_intelligence"],
        entity_hint_config: {},
        enabled: true,
      });
    });
  });

  it("toggles a source binding enabled state", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ProjectConnectorSettingsSection projectId="proj-123" />);

    await screen.findByText("Fixture source");
    await user.click(screen.getAllByRole("button", { name: "Disable" })[1]);

    await waitFor(() => {
      expect(projectsApi.updateSourceBinding).toHaveBeenCalledWith(
        "proj-123",
        "fixture.source.default",
        { enabled: false },
      );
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
